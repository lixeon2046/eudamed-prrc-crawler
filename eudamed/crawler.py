"""Crawl orchestration: paginated search index + per-actor detail fetch.

Both phases are resumable through checkpoint files in the data directory:
  index_pages.jsonl   one JSON object per fetched search page
  actors_index.json   merged, deduplicated actor index (written when complete)
  actors_detail.jsonl one JSON object per fetched actor detail

Supports cooperative cancellation (threading.Event) and progress callbacks,
so it can drive both the CLI and the GUI.
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import api

DATA_DIRNAME = "data"


def default_data_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    return os.path.join(root, DATA_DIRNAME)


class CrawlOptions:
    def __init__(self, data_dir=None, actor_type=api.DEFAULT_ACTOR_TYPE,
                 country=api.DEFAULT_COUNTRY, lang=api.DEFAULT_LANG,
                 page_size=api.MAX_PAGE_SIZE, index_workers=6, detail_workers=12,
                 fetch_company=False, fetch_prrc=True, classify_region=False,
                 limit=0):
        self.data_dir = data_dir or default_data_dir()
        self.actor_type = actor_type
        self.country = country
        self.lang = lang
        self.page_size = page_size
        self.index_workers = index_workers
        self.detail_workers = detail_workers
        self.fetch_company = fetch_company
        self.fetch_prrc = fetch_prrc
        self.classify_region = classify_region
        self.limit = limit

    @property
    def scope(self):
        c = (self.country or "ALL").upper()
        t = (self.actor_type or "").split(".")[-1].replace("-", "_") or "actors"
        s = "{}_{}".format(c, t)
        return "" if s == "CN_manufacturer" else "_" + s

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


class CrawlResult:
    def __init__(self):
        self.actors = []
        self.records = {}
        self.errors = []
        self.stopped = False
        self.elapsed = 0.0


class EudamedCrawler:
    def __init__(self, options=None, stop_event=None, progress=None):
        self.opt = options or CrawlOptions()
        self.stop = stop_event or threading.Event()
        self.progress = progress or (lambda **kw: None)
        self._lock = threading.Lock()

    def _log(self, phase, message, **kw):
        self.progress(phase=phase, message=message, **kw)

    def fetch_index(self):
        os.makedirs(self.opt.data_dir, exist_ok=True)
        if os.path.exists(self.opt.index_file) and not self.stop.is_set():
            with open(self.opt.index_file, "r", encoding="utf-8") as f:
                actors = json.load(f)
            if actors and "city" in actors[0]:
                self._log("index", "Loaded cached index: {} actors".format(len(actors)),
                          done=len(actors), total=len(actors))
                return actors
            self._log("index", "Cached index is old-format; rebuilding from page cache")

        first = api.search_page(0, self.opt.page_size, self.opt.actor_type,
                                self.opt.country, self.opt.lang)
        total = first.get("totalElements")
        total_pages = first.get("totalPages")
        self._log("index", "Search reports totalElements={} totalPages={}".format(total, total_pages),
                  total_pages=total_pages)

        pages = self._load_page_cache()
        if 0 not in pages:
            self._append_page_cache(0, first.get("content") or [])
            pages[0] = first.get("content") or []

        remaining = [p for p in range(1, total_pages) if p not in pages]
        done_count = len(pages)

        def fetch_page(p):
            if self.stop.is_set():
                return None
            data = api.search_page(p, self.opt.page_size, self.opt.actor_type,
                                   self.opt.country, self.opt.lang)
            rows = data.get("content") or []
            self._append_page_cache(p, rows)
            return p, rows

        if remaining:
            with ThreadPoolExecutor(max_workers=self.opt.index_workers) as ex:
                futures = [ex.submit(fetch_page, p) for p in remaining]
                for fut in as_completed(futures):
                    if self.stop.is_set():
                        break
                    res = fut.result()
                    if res is None:
                        continue
                    p, rows = res
                    pages[p] = rows
                    done_count += 1
                    if done_count % 5 == 0 or done_count == total_pages:
                        self._log("index", "index pages {}/{}".format(done_count, total_pages),
                                  done=done_count, total=total_pages)

        index = {}
        for p in sorted(pages):
            for row in pages[p]:
                a = api.row_to_actor(row)
                if a:
                    index[a["uuid"]] = a
        actors = sorted(index.values(), key=lambda a: (a.get("srn") or ""))

        with open(self.opt.index_file, "w", encoding="utf-8") as f:
            json.dump(actors, f, ensure_ascii=False, indent=1)
        self._log("index", "Index complete: {} actors".format(len(actors)),
                  done=len(actors), total=len(actors))
        return actors

    def _load_page_cache(self):
        pages = {}
        if os.path.exists(self.opt.pages_file):
            with open(self.opt.pages_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        pages[rec["page"]] = rec["rows"]
                    except Exception:
                        continue
        return pages

    def _append_page_cache(self, page, rows):
        with self._lock:
            with open(self.opt.pages_file, "a", encoding="utf-8") as f:
                f.write(json.dumps({"page": page, "rows": rows}, ensure_ascii=False) + "\n")

    def load_done(self):
        done = {}
        if os.path.exists(self.opt.detail_file):
            with open(self.opt.detail_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if rec.get("uuid"):
                        done[rec["uuid"]] = rec
        return done

    def _append_detail(self, rec):
        with self._lock:
            with open(self.opt.detail_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _fetch_one(self, actor):
        detail = api.actor_detail(actor["uuid"], self.opt.lang)
        rec = {
            "uuid": actor["uuid"],
            "srn": actor.get("srn"),
            "name": actor.get("name"),
            "city": actor.get("city"),
            "postalZone": actor.get("postalZone"),
            "status": "ok",
        }
        if self.opt.fetch_prrc:
            rec["prrc"] = api.extract_prrc(detail)
            rec["prrcCount"] = len(rec["prrc"])
        if self.opt.fetch_company:
            rec["company"] = api.extract_company(detail)
        return rec

    def fetch_details(self, actors):
        os.makedirs(self.opt.data_dir, exist_ok=True)
        done = self.load_done()
        if self.opt.fetch_company:
            done = {u: r for u, r in done.items() if "company" in r}
        todo = [a for a in actors if a["uuid"] not in done]
        total = len(actors)
        self._log("detail", "Resuming: {} already fetched; to fetch: {}".format(len(done), len(todo)),
                  done=len(done), total=total)

        errors = []
        count = 0
        start = time.time()
        if todo and not self.stop.is_set():
            with ThreadPoolExecutor(max_workers=self.opt.detail_workers) as ex:
                futures = {ex.submit(self._fetch_one, a): a for a in todo}
                for fut in as_completed(futures):
                    if self.stop.is_set():
                        for f2 in futures:
                            f2.cancel()
                        break
                    a = futures[fut]
                    try:
                        rec = fut.result()
                        self._append_detail(rec)
                        done[a["uuid"]] = rec
                    except Exception as e:  # noqa: BLE001
                        errors.append({"uuid": a["uuid"], "srn": a.get("srn"), "error": repr(e)})
                    count += 1
                    if count % 50 == 0 or count == len(todo):
                        rate = count / max(1e-6, time.time() - start)
                        eta = (len(todo) - count) / rate if rate else 0
                        self._log("detail",
                                  "progress {}/{} ({:.1f}/s, eta {:.0f}s)".format(count, len(todo), rate, eta),
                                  done=len(done), total=total, rate=rate, eta=eta)

        if errors:
            with open(self.opt.errors_file, "w", encoding="utf-8") as f:
                json.dump(errors, f, ensure_ascii=False, indent=1)
            self._log("detail", "{} errors written to {}".format(len(errors), self.opt.errors_file))
        return done, errors

    def run(self):
        t0 = time.time()
        result = CrawlResult()
        actors = self.fetch_index()
        if self.stop.is_set():
            result.stopped = True
            result.actors = actors
            return result
        if self.opt.limit and self.opt.limit > 0:
            actors = actors[:self.opt.limit]
        done, errors = self.fetch_details(actors)
        result.actors = actors
        result.records = done
        result.errors = errors
        result.stopped = self.stop.is_set()
        result.elapsed = time.time() - t0
        self._log("done", "Finished in {:.0f}s: {} actors, {} records, {} errors".format(
            result.elapsed, len(actors), len(done), len(errors)))
        return result
