#!/usr/bin/env python3
"""Command-line interface for the EUDAMED PRRC crawler."""
import argparse
import os
import sys

from eudamed import api
from eudamed.client import configure
from eudamed.crawler import CrawlOptions, EudamedCrawler
from eudamed.export import export


def make_progress(verbose=True):
    def progress(**kw):
        if verbose and kw.get("message"):
            print("[{}] {}".format(kw.get("phase", ""), kw["message"]), flush=True)
    return progress


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="EUDAMED economic-operator PRRC crawler (public data).")
    ap.add_argument("--country", default=api.DEFAULT_COUNTRY,
                    help="ISO2 country filter (default: CN). Empty = all countries.")
    ap.add_argument("--actor-type", default=api.DEFAULT_ACTOR_TYPE,
                    help="actor type code (default: refdata.actor-type.manufacturer)")
    ap.add_argument("--lang", default=api.DEFAULT_LANG)
    ap.add_argument("--page-size", type=int, default=api.MAX_PAGE_SIZE)
    ap.add_argument("--index-workers", type=int, default=6)
    ap.add_argument("--workers", type=int, default=12, help="detail fetch concurrency")
    ap.add_argument("--delay", type=float, default=0.0, help="per-request delay (seconds)")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--attempts", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="limit actors (0 = all)")
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--company", action="store_true", help="also fetch company contact/address")
    ap.add_argument("--region", action="store_true", help="classify Chinese actors by region")
    ap.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    ap.add_argument("--split", type=int, default=0,
                    help="split output every N rows into part01, part02... (0 = single file)")
    ap.add_argument("--output", default=None)
    ap.add_argument("--skip-crawl", action="store_true",
                    help="skip crawling; rebuild export from cached data")
    ap.add_argument("-q", "--quiet", action="store_true")
    args = ap.parse_args(argv)

    configure(timeout=args.timeout, attempts=args.attempts, delay=args.delay)

    country = (args.country or "").strip()
    opt = CrawlOptions(
        data_dir=args.data_dir,
        actor_type=args.actor_type,
        country=country or None,
        lang=args.lang,
        page_size=args.page_size,
        index_workers=args.index_workers,
        detail_workers=args.workers,
        fetch_company=args.company,
        fetch_prrc=True,
        classify_region=args.region,
        limit=args.limit,
    )

    out = args.output
    if out is None:
        tag = (country or "ALL").upper()
        out = os.path.join(os.getcwd(),
                           "EUDAMED_PRRC_{}{}".format(tag, "_Region" if args.region else "") +
                           (".csv" if args.format == "csv" else ".xlsx"))

    crawler = EudamedCrawler(opt, progress=make_progress(not args.quiet))

    if args.skip_crawl:
        actors = crawler.fetch_index()
        records = crawler.load_done()
        if args.limit:
            actors = actors[:args.limit]
    else:
        result = crawler.run()
        actors, records = result.actors, result.records

    if not actors:
        print("No actors to export.", file=sys.stderr)
        return 1

    paths = export(records, actors, out, fmt=args.format,
                   with_region=args.region, with_company=args.company,
                   split_rows=args.split)
    if not args.quiet:
        for p in paths:
            print("Wrote:", p, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
