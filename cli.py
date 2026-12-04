#!/usr/bin/env python3
"""Command-line interface for the EUDAMED PRRC crawler (v1.1)."""
import argparse
import os
import signal
import sys
import threading

from eudamed import __version__, api
from eudamed.client import RateLimited, configure, reset_rate_limit
from eudamed.crawler import CrawlOptions, EudamedCrawler
from eudamed.export import export

EXIT_OK = 0
EXIT_NO_DATA = 1
EXIT_ERRORS = 2
EXIT_RATE_LIMITED = 3
EXIT_INTERRUPTED = 130


def make_progress(verbose=True):
    def progress(**kw):
        if verbose and kw.get("message"):
            print("[{}] {}".format(kw.get("phase", ""), kw["message"]), flush=True)
    return progress


def install_sigint(stop_event):
    def handler(signum, frame):  # noqa: ARG001
        if stop_event.is_set():
            raise KeyboardInterrupt
        print("\nStop requested — finishing in-flight requests… "
              "(press Ctrl+C again to force quit)", file=sys.stderr, flush=True)
        stop_event.set()
    try:
        signal.signal(signal.SIGINT, handler)
    except (ValueError, OSError):  # not the main thread / unsupported platform
        pass


def build_parser():
    parser = argparse.ArgumentParser(
        description="EUDAMED economic-operator PRRC crawler (public data).")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument("--country", default=api.DEFAULT_COUNTRY,
                        help="ISO2 country filter (default: CN). Empty = all countries.")
    parser.add_argument("--actor-type", default=api.DEFAULT_ACTOR_TYPE,
                        help="actor type code (default: refdata.actor-type.manufacturer)")
    parser.add_argument("--lang", default=api.DEFAULT_LANG,
                        help="response language (non-en uses a separate cache)")
    parser.add_argument("--page-size", type=int, default=api.DEFAULT_PAGE_SIZE,
                        help="search page size, clamped to %d (server cap)" % api.MAX_PAGE_SIZE)
    parser.add_argument("--index-workers", type=int, default=4,
                        help="parallel search-page requests (default: 4)")
    parser.add_argument("--workers", type=int, default=6, help="detail fetch concurrency")
    parser.add_argument("--delay", type=float, default=0.0, help="per-request delay (seconds)")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--refresh-hours", type=float, default=6.0,
                        help="revalidate the cached index after N hours (0 = always)")
    parser.add_argument("--limit", type=int, default=0, help="limit actors (0 = all)")
    parser.add_argument("--max-pages", type=int, default=0,
                        help="only crawl the first N index pages (testing; not cached as complete)")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--company", action="store_true", help="also fetch company contact/address")
    parser.add_argument("--region", action="store_true", help="classify Chinese actors by region")
    parser.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    parser.add_argument("--split", type=int, default=0,
                        help="split output every N rows into part01, part02... (0 = single file)")
    parser.add_argument("--output", default=None)
    parser.add_argument("--skip-crawl", action="store_true",
                        help="skip crawling; rebuild export from cached data (offline)")
    parser.add_argument("-q", "--quiet", action="store_true")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    configure(timeout=args.timeout, attempts=args.attempts, delay=args.delay)
    reset_rate_limit()

    country = (args.country or "").strip()
    page_size = api.clamp_page_size(args.page_size)
    if page_size != args.page_size and not args.quiet:
        print("Note: --page-size clamped to {} (server cap).".format(page_size),
              file=sys.stderr)

    option = CrawlOptions(
        data_dir=args.data_dir,
        actor_type=args.actor_type,
        country=country or None,
        lang=args.lang,
        page_size=page_size,
        index_workers=args.index_workers,
        detail_workers=args.workers,
        fetch_company=args.company,
        fetch_prrc=True,
        classify_region=args.region,
        limit=args.limit,
        refresh_hours=args.refresh_hours,
        max_pages=args.max_pages,
    )

    output = args.output
    if output is None:
        tag = (country or "ALL").upper()
        output = os.path.join(
            os.getcwd(),
            "EUDAMED_PRRC_{}{}".format(tag, "_Region" if args.region else "")
            + (".csv" if args.format == "csv" else ".xlsx"))

    stop_event = threading.Event()
    install_sigint(stop_event)
    crawler = EudamedCrawler(option, stop_event=stop_event,
                             progress=make_progress(not args.quiet))

    result = None
    interrupted = False
    try:
        if args.skip_crawl:
            actors = crawler.fetch_index(offline=True)
            records = crawler.load_done()
            if args.limit:
                actors = actors[:args.limit]
        else:
            result = crawler.run()
            interrupted = result.stopped
            if result.rate_limited:
                if not args.quiet:
                    print("Rate limited: {}".format(result.error), file=sys.stderr)
                    print("Progress is saved; re-run later (same command) to resume.",
                          file=sys.stderr)
                return EXIT_RATE_LIMITED
            if result.error and not result.actors:
                print("Crawl failed: {}".format(result.error), file=sys.stderr)
                return EXIT_ERRORS
            actors, records = result.actors, result.records
            if result.stopped and not result.actors:
                return EXIT_INTERRUPTED
    except RateLimited as exc:
        print("Rate limited: {}".format(exc), file=sys.stderr)
        return EXIT_RATE_LIMITED
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return EXIT_INTERRUPTED
    except Exception as exc:  # noqa: BLE001
        print("Crawl failed: {}".format(exc), file=sys.stderr)
        return EXIT_ERRORS

    if not actors:
        print("No actors to export.", file=sys.stderr)
        return EXIT_NO_DATA

    paths = export(records, actors, output, fmt=args.format,
                   with_region=args.region, with_company=args.company,
                   split_rows=args.split)
    if not args.quiet:
        for path in paths:
            print("Wrote:", path, flush=True)
        missing = len(actors) - len(records)
        if missing > 0:
            print("Warning: {} actors have no detail record (not fetched or failed)."
                  .format(missing), file=sys.stderr)
    errors = result.errors if result is not None else []
    if errors:
        if not args.quiet:
            print("{} detail errors; see detail_errors*.json.".format(len(errors)),
                  file=sys.stderr)
        return EXIT_ERRORS
    if interrupted:
        return EXIT_INTERRUPTED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
