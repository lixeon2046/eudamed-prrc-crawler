"""Unit tests for the resumable index/detail crawler (v1.1)."""
import json
import os
import shutil
import sys
import time
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed import crawler as crawler_module  # noqa: E402
from eudamed.client import RateLimited  # noqa: E402
from eudamed.crawler import CrawlOptions, EudamedCrawler  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TOTAL_PAGES = 3
ROWS_PER_PAGE = 2


def make_row(page, index):
    number = page * 100 + index
    return {
        "uuid": "uuid-{}-{}".format(page, index),
        "srn": "CN-MF-{:06d}".format(number),
        "names": {"textByDefaultLanguage": "Actor {}".format(number)},
        "countryIso2Code": "CN",
        "countryName": "China",
        "cityName": "Ningbo",
        "postalZone": "315000",
        "geographicalAddress": "Test Road 1",
        "versionNumber": 1,
        "latestVersion": True,
    }


class FakeSearch:
    def __init__(self, fail_page=None):
        self.calls = []
        self.fail_page = fail_page

    def __call__(self, page, page_size=100, actor_type=None, country=None, lang=None):
        self.calls.append(page)
        if self.fail_page is not None and page == self.fail_page:
            raise RateLimited("HTTP 429 during index", retry_after=1200)
        rows = [make_row(page, index) for index in range(ROWS_PER_PAGE)]
        return {"content": rows, "totalElements": TOTAL_PAGES * ROWS_PER_PAGE,
                "totalPages": TOTAL_PAGES}


class CrawlerTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = os.path.join(HERE, "_runs", "crawler_{}_{}".format(os.getpid(), time.time_ns()))
        os.makedirs(self.data_dir, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.data_dir, ignore_errors=True)

    def options(self, **kwargs):
        defaults = dict(data_dir=self.data_dir, page_size=100, index_workers=1,
                        detail_workers=1, refresh_hours=6)
        defaults.update(kwargs)
        return CrawlOptions(**defaults)

    def test_stop_during_index_does_not_write_index(self):
        fake = FakeSearch()
        stop = threading.Event()

        def progress(**kwargs):
            if kwargs.get("phase") == "index" and kwargs.get("total_pages"):
                stop.set()

        crawl = EudamedCrawler(self.options(), stop_event=stop, progress=progress)
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            actors = crawl.fetch_index()

        self.assertEqual(len(actors), ROWS_PER_PAGE)  # page 0 only
        self.assertFalse(os.path.exists(crawl.opt.index_file))
        self.assertTrue(os.path.exists(crawl.opt.pages_file))
        self.assertFalse(crawl.index_complete)

    def test_resume_completes_and_writes_meta(self):
        with mock.patch.object(crawler_module.api, "search_page", new=FakeSearch()):
            crawl = EudamedCrawler(self.options())
            actors = crawl.fetch_index()

        self.assertEqual(len(actors), TOTAL_PAGES * ROWS_PER_PAGE)
        self.assertTrue(os.path.exists(crawl.opt.index_file))
        self.assertFalse(os.path.exists(crawl.opt.index_file + ".tmp"))
        with open(crawl.opt.meta_file, encoding="utf-8") as handle:
            meta = json.load(handle)
        self.assertTrue(meta["complete"])
        self.assertEqual(meta["total_pages"], TOTAL_PAGES)

    def test_fresh_index_skips_network(self):
        with mock.patch.object(crawler_module.api, "search_page", new=FakeSearch()):
            EudamedCrawler(self.options()).fetch_index()

        def explode(*args, **kwargs):
            raise AssertionError("network must not be used for a fresh index")

        with mock.patch.object(crawler_module.api, "search_page", new=explode):
            actors = EudamedCrawler(self.options()).fetch_index()
        self.assertEqual(len(actors), TOTAL_PAGES * ROWS_PER_PAGE)

    def test_stale_index_is_refreshed(self):
        with mock.patch.object(crawler_module.api, "search_page", new=FakeSearch()):
            crawl = EudamedCrawler(self.options())
            crawl.fetch_index()
        with open(crawl.opt.meta_file, "r", encoding="utf-8") as handle:
            meta = json.load(handle)
        meta["fetched_at"] = 0
        with open(crawl.opt.meta_file, "w", encoding="utf-8") as handle:
            json.dump(meta, handle)

        fake = FakeSearch()
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            EudamedCrawler(self.options()).fetch_index()
        self.assertEqual(sorted(fake.calls), [0, 1, 2])

    def test_corrupt_index_is_rebuilt_from_page_cache(self):
        with mock.patch.object(crawler_module.api, "search_page", new=FakeSearch()):
            crawl = EudamedCrawler(self.options())
            crawl.fetch_index()
        with open(crawl.opt.index_file, "w", encoding="utf-8") as handle:
            handle.write("{not json")

        fake = FakeSearch()
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            actors = EudamedCrawler(self.options()).fetch_index()
        self.assertEqual(len(actors), TOTAL_PAGES * ROWS_PER_PAGE)
        self.assertEqual(sorted(fake.calls), [0])  # page cache was still fresh

    def test_max_pages_builds_partial_index_without_caching(self):
        fake = FakeSearch()
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            crawl = EudamedCrawler(self.options(max_pages=2))
            actors = crawl.fetch_index()
        self.assertEqual(len(actors), 2 * ROWS_PER_PAGE)
        self.assertEqual(sorted(fake.calls), [0, 1])
        self.assertFalse(os.path.exists(crawl.opt.index_file))
        self.assertFalse(crawl.index_complete)

    def test_rate_limit_during_index_aborts_run(self):
        fake = FakeSearch(fail_page=1)
        crawl = EudamedCrawler(self.options())
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            result = crawl.run()
        self.assertTrue(result.rate_limited)
        self.assertFalse(result.index_complete)
        self.assertFalse(os.path.exists(crawl.opt.index_file))
        self.assertIn("429", result.error)

    def test_details_are_fetched_and_checkpointed(self):
        fake = FakeSearch()
        detail = {"actorDataPublicView": {
            "regulatoryComplianceResponsibles": [
                {"firstName": "San", "familyName": "Zhang",
                 "telephone": "123", "electronicMail": "san@example.com"},
            ],
        }}
        with mock.patch.object(crawler_module.api, "search_page", new=fake), \
                mock.patch.object(crawler_module.api, "actor_detail", return_value=detail):
            crawl = EudamedCrawler(self.options(limit=1))
            result = crawl.run()

        self.assertEqual(len(result.actors), 1)
        self.assertEqual(len(result.records), 1)
        record = list(result.records.values())[0]
        self.assertEqual(record["prrc"][0]["email"], "san@example.com")
        self.assertFalse(result.rate_limited)

    def test_legacy_v10_cache_is_rebuilt(self):
        # v1.0 wrote pages without "ts" and no index_meta at all.
        crawl = EudamedCrawler(self.options())
        with open(crawl.opt.index_file, "w", encoding="utf-8") as handle:
            json.dump([{"uuid": "old", "srn": "CN-MF-000000"}], handle)
        with open(crawl.opt.pages_file, "w", encoding="utf-8") as handle:
            for page in range(TOTAL_PAGES):
                rows = [make_row(page, index) for index in range(ROWS_PER_PAGE)]
                handle.write(json.dumps({"page": page, "rows": rows}) + "\n")

        fake = FakeSearch()
        with mock.patch.object(crawler_module.api, "search_page", new=fake):
            actors = EudamedCrawler(self.options()).fetch_index()
        self.assertEqual(len(actors), TOTAL_PAGES * ROWS_PER_PAGE)
        self.assertEqual(sorted(fake.calls), [0, 1, 2])

    def test_language_uses_a_separate_scope(self):
        self.assertEqual(self.options(lang="en").scope, "")
        self.assertNotEqual(self.options(lang="de").scope, "")

    def test_offline_mode_requires_index(self):
        crawl = EudamedCrawler(self.options())
        with self.assertRaises(crawler_module.CrawlerError):
            crawl.fetch_index(offline=True)


if __name__ == "__main__":
    unittest.main()
