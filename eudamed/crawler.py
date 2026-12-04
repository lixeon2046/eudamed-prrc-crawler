"""Crawl orchestration: paginated search index + per-actor detail fetch.

Both phases are resumable through checkpoint files in the data directory:

======================  =====================================================
index_pages.jsonl       one JSON object per fetched search page (with ts)
actors_index.json       merged, deduplicated actor index (atomic write)
index_meta.json         when/how the index was built (TTL + completeness)
actors_detail.jsonl     one JSON object per fetched actor detail
detail_errors.json      actors whose detail fetch failed
======================  =====================================================

Design rules for v1.1:

* a checkpoint written while the crawl is stopping is never trusted;
* ``actors_index.json`` is only written after every page was fetched, and
  only through a temporary file + ``os.replace`` (no truncated JSON);
* the index is revalidated after ``refresh_hours`` so new actors appear;
* HTTP 429 aborts the run with :class:`~eudamed.client.RateLimited` instead
  of sleeping through a 20-40 minute penalty window.

Supports cooperative cancellation (threading.Event) and progress callbacks,
so it can drive both the CLI and the GUI.
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import api
from .client import CrawlerError, RateLimited

DATA_DIRNAME = "data"
DEFAULT_REFRESH_HOURS = 6.0


def default_data_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    return os.path.join(root, DATA_DIRNAME)


def _atomic_write_json(path, payload):
    """Write JSON next to *path*, then replace it atomically."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


class CrawlOptions:
    def __init__(self, data_dir=None, actor_type=api.DEFAULT_ACTOR_TYPE,
                 country=api.DEFAULT_COUNTRY, lang=api.DEFAULT_LANG,
                 page_size=api.DEFAULT_PAGE_SIZE, index_workers=4, detail_workers=6,
                 fetch_company=False, fetch_prrc=True, classify_region=False,
                 limit=0, refresh_hours=DEFAULT_REFRESH_HOURS, max_pages=0):
        self.data_dir = data_dir or default_data_dir()
        self.actor_type = actor_type
        self.country = country
        self.lang = lang
        self.page_size = api.clamp_page_size(page_size)
        self.index_workers = max(1, int(index_workers))
        self.detail_workers = max(1, int(detail_workers))
        self.fetch_company = fetch_company
        self.fetch_prrc = fetch_prrc
        self.classify_region = classify_region
        self.limit = limit
        self.refresh_hours = float(refresh_hours)
        self.max_pages = max(0, int(max_pages or 0))

    @property
    def scope(self):
        country = (self.country or "ALL").upper()
        actor = (self.actor_type or "").split(".")[-1].replace("-", "_") or "actors"
        scope = "{}_{}".format(country, actor)
        # English is the historical default and keeps v1.0 cache names.
        lang = (self.lang or "en").lower()
        if lang != "en":
            scope += "_{}".format(lang)
        return "" if scope == "CN_manufacturer" else "_" + scope

    @property
    def index_file(self):
        return os.path.join(self.data_dir, "actors_index{}.json".format(self.scope))

    @property
    def pages_file(self):
        return os.path.join(self.data_dir, "index_pages{}.jsonl".format(self.scope))

    @property
    def detail_file(self):
        return os.path.join(self.data_dir, "actors_detail{}.jsonl".format(self.scope))

    @property
    def errors_file(self):
        return os.path.join(self.data_dir, "detail_errors{}.json".format(self.scope))

    @property
    def meta_file(self):
        return os.path.join(self.data_dir, "index_meta{}.json".format(self.scope))


class CrawlResult:
    def __init__(self):
        self.actors = []
        self.records = {}
        self.errors = []
        self.stopped = False
        self.rate_limited = False
        self.index_complete = False
        self.error = None
        self.elapsed = 0.0


class EudamedCrawler:
    def __init__(self, options=None, stop_event=None, progress=None):
        self.opt = options or CrawlOptions()
        self.stop = stop_event or threading.Event()
        self.progress = progress or (lambda **kw: None)
        self._lock = threading.Lock()
        self.rate_limited = False
        self.rate_limit_error = None
        self.index_complete = False

    # ------------------------------------------------------------------ utils
    def _log(self, phase, message, **kw):
        self.progress(phase=phase, message=message, **kw)

    def _abort_for_rate_limit(self, exc):
        self.rate_limited = True
        self.rate_limit_error = str(exc)
        self.stop.set()
        self._log("rate_limit", str(exc))

    def _load_meta(self):
        try:
            with open(self.opt.meta_file, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:  # noqa: BLE001
            return {}

    def _index_is_fresh(self, meta):
        if not meta or not meta.get("complete") or not meta.get("fetched_at"):
            return False
        if int(meta.get("page_size") or 0) != int(self.opt.page_size):
            return False
        if (meta.get("lang") or "en").lower() != (self.opt.lang or "en").lower():
            return False
        if self.opt.refresh_hours <= 0:
            return False
        age = time.time() - float(meta["fetched_at"])
        return age < self.opt.refresh_hours * 3600

    def _load_index(self):
        try:
            with open(self.opt.index_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else None
        except FileNotFoundError:
            return None
        except Exception as exc:  # noqa: BLE001
            self._log("index", "Cached index is unreadable ({}); rebuilding".format(exc))
            return None

    # ------------------------------------------------------------- index phase
    def fetch_index(self, force=False, offline=False):
        os.makedirs(self.opt.data_dir, exist_ok=True)
        meta = self._load_meta()
        cached = self._load_index()

        if offline:
            if cached is None:
                raise CrawlerError(
                    "No cached index in {}; run once without --skip-crawl first."
                    .format(self.opt.data_dir))
            self.index_complete = bool(meta.get("complete"))
            self._log("index", "Loaded cached index: {} actors (offline)".format(len(cached)),
                      done=len(cached), total=len(cached))
            return cached

        if cached is not None and not force and self._index_is_fresh(meta):
            age_h = (time.time() - float(meta["fetched_at"])) / 3600.0
            self.index_complete = True
            self._log("index",
                      "Loaded cached index: {} actors (age {:.1f}h, refresh after {:.0f}h)"
                      .format(len(cached), age_h, self.opt.refresh_hours),
                      done=len(cached), total=len(cached))
            return cached

        first = api.search_page(0, self.opt.page_size, self.opt.actor_type,
                                self.opt.country, self.opt.lang)
        total = int(first.get("totalElements") or 0)
        total_pages = int(first.get("totalPages") or 0)
        if total_pages <= 0:
            raise CrawlerError("Search returned no pages (totalElements={})".format(total))
        # A complete-but-stale index is refreshed page by page; an interrupted
        # crawl (no meta, or meta.complete=false) resumes from fresh pages.
        stale_complete = bool(cached is not None and meta.get("complete"))
        refresh_all = bool(force or stale_complete)
        if meta.get("total_elements") and int(meta["total_elements"]) != total:
            refresh_all = True
        limit_pages = total_pages
        partial = False
        if self.opt.max_pages and self.opt.max_pages < total_pages:
            limit_pages = self.opt.max_pages
            partial = True
        self._log("index",
                  "Search reports totalElements={} totalPages={}{}".format(
                      total, total_pages,
                      " (testing: first {} pages)".format(limit_pages) if partial else ""),
                  total_pages=total_pages)

        pages = self._load_page_cache()
        for page in list(pages):
            if page >= limit_pages:
                del pages[page]

        now = time.time()
        if refresh_all:
            cutoff = now
        elif self.opt.refresh_hours > 0:
            cutoff = now - self.opt.refresh_hours * 3600
        else:
            cutoff = now
        first_rows = first.get("content") or []
        self._append_page_cache(0, first_rows, now)
        pages[0] = {"rows": first_rows, "ts": now}

        remaining = [page for page in range(1, limit_pages)
                     if page not in pages or float(pages[page].get("ts") or 0) < cutoff]

        present = {page for page in pages if page < limit_pages}
        fetched = 0

        def fetch_page(page):
            if self.stop.is_set():
                return None
            data = api.search_page(page, self.opt.page_size, self.opt.actor_type,
                                   self.opt.country, self.opt.lang)
            rows = data.get("content") or []
            self._append_page_cache(page, rows, time.time())
            return page, rows

        if remaining:
            with ThreadPoolExecutor(max_workers=self.opt.index_workers) as pool:
                futures = [pool.submit(fetch_page, page) for page in remaining]
                for future in as_completed(futures):
                    if self.stop.is_set():
                        for pending in futures:
                            pending.cancel()
                        break
                    try:
                        result = future.result()
                    except RateLimited as exc:
                        self._abort_for_rate_limit(exc)
                        for pending in futures:
                            pending.cancel()
                        break
                    if result is None:
                        continue
                    page, rows = result
                    pages[page] = {"rows": rows, "ts": time.time()}
                    present.add(page)
                    fetched += 1
                    if fetched % 5 == 0 or len(present) == limit_pages:
                        self._log("index", "index pages {}/{}".format(len(present), limit_pages),
                                  done=len(present), total=limit_pages)

        if self.stop.is_set():
            self.index_complete = False
            cached_now = self._count_cached_pages(pages, limit_pages)
            self._log("index",
                      "Stopped during index: {}/{} pages cached; no index written "
                      "(resume will continue from the page cache).".format(
                          cached_now, limit_pages))
            return self._actors_from_pages(pages, limit_pages)

        missing = [page for page in range(limit_pages) if page not in pages]
        if missing:
            raise CrawlerError(
                "Index incomplete: {} of {} pages missing (first: {}). "
                "Re-run to fetch them.".format(len(missing), limit_pages, missing[:5]))

        actors = self._actors_from_pages(pages, limit_pages)
        if partial:
            self.index_complete = False
            self._log("index",
                      "Partial index built from the first {} of {} pages ({} actors); "
                      "not cached as complete.".format(limit_pages, total_pages, len(actors)),
                      done=len(actors), total=len(actors))
            return actors

        if total and len(actors) < total * 0.98:
            self._log("index",
                      "Warning: index has {} actors but search reported {} "
                      "(check for missing pages).".format(len(actors), total))
        _atomic_write_json(self.opt.index_file, actors)
        _atomic_write_json(self.opt.meta_file, {
            "scope": self.opt.scope or "CN_manufacturer",
            "lang": self.opt.lang,
            "page_size": self.opt.page_size,
            "total_elements": total,
            "total_pages": total_pages,
            "actors": len(actors),
            "fetched_at": time.time(),
            "complete": True,
            "version": 2,
        })
        self.index_complete = True
        self._log("index", "Index complete: {} actors".format(len(actors)),
                  done=len(actors), total=len(actors))
        return actors

    def _actors_from_pages(self, pages, limit_pages):
        index = {}
        for page in range(limit_pages):
            record = pages.get(page) or {}
            for row in record.get("rows") or []:
                actor = api.row_to_actor(row)
                if actor:
                    index[actor["uuid"]] = actor
        return sorted(index.values(), key=lambda item: (item.get("srn") or ""))

    def _count_cached_pages(self, pages, limit_pages):
        return sum(1 for page in range(limit_pages) if page in pages)

    def _load_page_cache(self):
        pages = {}
        if not os.path.exists(self.opt.pages_file):
            return pages
        with open(self.opt.pages_file, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    page = int(record["page"])
                    pages[page] = {"rows": record.get("rows") or [],
                                   "ts": float(record.get("ts") or 0)}
                except Exception:  # noqa: BLE001
                    continue
        return pages

    def _append_page_cache(self, page, rows, ts):
        record = {"page": int(page), "rows": rows, "ts": ts}
        with self._lock:
            with open(self.opt.pages_file, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())

    # ------------------------------------------------------------ detail phase
    def load_done(self):
        done = {}
        if not os.path.exists(self.opt.detail_file):
            return done
        with open(self.opt.detail_file, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except Exception:  # noqa: BLE001
                    continue
                if record.get("uuid"):
                    done[record["uuid"]] = record
        return done

    def _append_detail(self, record):
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self._lock:
            with open(self.opt.detail_file, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
                os.fsync(handle.fileno())

    def _fetch_one(self, actor):
        detail = api.actor_detail(actor["uuid"], self.opt.lang)
        record = {
            "uuid": actor["uuid"],
            "srn": actor.get("srn"),
            "name": actor.get("name"),
            "city": actor.get("city"),
            "postalZone": actor.get("postalZone"),
            "status": "ok",
            "lang": self.opt.lang,
        }
        if self.opt.fetch_prrc:
            record["prrc"] = api.extract_prrc(detail)
            record["prrcCount"] = len(record["prrc"])
        if self.opt.fetch_company:
            record["company"] = api.extract_company(detail)
        return record

    def fetch_details(self, actors):
        os.makedirs(self.opt.data_dir, exist_ok=True)
        done = self.load_done()
        if self.opt.fetch_company:
            done = {uuid: rec for uuid, rec in done.items() if "company" in rec}
        if self.opt.fetch_prrc:
            done = {uuid: rec for uuid, rec in done.items() if "prrc" in rec}
        todo = [actor for actor in actors if actor["uuid"] not in done]
        total = len(actors)
        already = total - len(todo)
        self._log("detail", "Resuming: {} already fetched; to fetch: {}".format(
            already, len(todo)), done=already, total=total)

        errors = []
        count = 0
        start = time.time()
        if todo and not self.stop.is_set():
            with ThreadPoolExecutor(max_workers=self.opt.detail_workers) as pool:
                futures = {pool.submit(self._fetch_one, actor): actor for actor in todo}
                for future in as_completed(futures):
                    if self.stop.is_set():
                        for pending in futures:
                            pending.cancel()
                        break
                    actor = futures[future]
                    try:
                        record = future.result()
                    except RateLimited as exc:
                        self._abort_for_rate_limit(exc)
                        for pending in futures:
                            pending.cancel()
                        break
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"uuid": actor["uuid"], "srn": actor.get("srn"),
                                       "error": repr(exc)})
                    else:
                        self._append_detail(record)
                        done[actor["uuid"]] = record
                    count += 1
                    if count % 50 == 0 or count == len(todo):
                        rate = count / max(1e-6, time.time() - start)
                        eta = (len(todo) - count) / rate if rate else 0
                        self._log("detail",
                                  "progress {}/{} ({:.1f}/s, eta {:.0f}s)".format(
                                      count, len(todo), rate, eta),
                                  done=already + count, total=total, rate=rate, eta=eta)

        if errors:
            _atomic_write_json(self.opt.errors_file, errors)
            self._log("detail", "{} errors written to {}".format(
                len(errors), self.opt.errors_file))
        return done, errors

    # ------------------------------------------------------------------ runner
    def run(self):
        started = time.time()
        result = CrawlResult()
        try:
            actors = self.fetch_index()
        except RateLimited as exc:
            self._abort_for_rate_limit(exc)
            result.rate_limited = True
            result.stopped = True
            result.error = str(exc)
            result.elapsed = time.time() - started
            self._log("done", "Rate limited before the detail phase: {}".format(exc))
            return result
        except CrawlerError as exc:
            result.error = str(exc)
            result.elapsed = time.time() - started
            self._log("done", "Crawl failed: {}".format(exc))
            return result

        result.index_complete = self.index_complete
        if self.stop.is_set():
            result.stopped = True
            result.actors = actors
            result.error = self.rate_limit_error if self.rate_limited else "stopped"
            result.rate_limited = self.rate_limited
            result.elapsed = time.time() - started
            return result

        if self.opt.limit and self.opt.limit > 0:
            actors = actors[:self.opt.limit]
        done, errors = self.fetch_details(actors)
        result.actors = actors
        result.records = done
        result.errors = errors
        result.rate_limited = self.rate_limited
        result.stopped = self.stop.is_set()
        result.error = self.rate_limit_error if self.rate_limited else None
        result.elapsed = time.time() - started
        if self.rate_limited:
            self._log("done", "Rate limited: {}".format(self.rate_limit_error))
        else:
            self._log("done", "Finished in {:.0f}s: {} actors, {} records, {} errors".format(
                result.elapsed, len(actors), len(done), len(errors)))
        return result
