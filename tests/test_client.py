"""Unit tests for the 429 handling in eudamed.client."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed import client  # noqa: E402


class FakeResponse:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = "" if payload is None else str(payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        return self.responses.pop(0)


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.originals = dict(client.CONFIG)
        client.reset_rate_limit()
        client.CONFIG["jitter"] = 0.0

    def tearDown(self):
        client.CONFIG.clear()
        client.CONFIG.update(self.originals)
        client.reset_rate_limit()

    def test_parse_retry_after_seconds(self):
        self.assertEqual(client.parse_retry_after("120"), 120.0)
        self.assertEqual(client.parse_retry_after("0"), 0.0)
        self.assertIsNone(client.parse_retry_after(""))

    def test_long_retry_after_aborts_without_sleeping(self):
        client.configure(attempts=1, rate_limit_wait=5, rate_limit_abort_after=2)
        session = FakeSession([FakeResponse(429, headers={"Retry-After": "1200"})])
        started = time.time()
        with mock.patch.object(client, "get_session", return_value=session), \
                mock.patch.object(client.time, "sleep") as sleep:
            with self.assertRaises(client.RateLimited) as ctx:
                client.get_json("https://example.invalid/api")
        self.assertLess(time.time() - started, 1.0)
        sleep.assert_not_called()
        self.assertGreaterEqual(ctx.exception.retry_after, 1000)

    def test_short_retry_after_is_honoured_once(self):
        client.configure(attempts=2, rate_limit_wait=60, rate_limit_abort_after=2)
        session = FakeSession([
            FakeResponse(429, headers={"Retry-After": "1"}),
            FakeResponse(200, payload={"ok": True}),
        ])
        with mock.patch.object(client, "get_session", return_value=session), \
                mock.patch.object(client.time, "sleep") as sleep:
            self.assertEqual(client.get_json("https://example.invalid/api"), {"ok": True})
        self.assertTrue(sleep.called)
        self.assertGreaterEqual(sleep.call_args_list[0][0][0], 1.0)

    def test_two_consecutive_429s_abort(self):
        client.configure(attempts=3, rate_limit_wait=60, rate_limit_abort_after=2)
        session = FakeSession([
            FakeResponse(429, headers={"Retry-After": "1"}),
            FakeResponse(429, headers={"Retry-After": "1"}),
        ])
        with mock.patch.object(client, "get_session", return_value=session), \
                mock.patch.object(client.time, "sleep"):
            with self.assertRaises(client.RateLimited):
                client.get_json("https://example.invalid/api")

    def test_200_resets_streak(self):
        client.configure(attempts=2, rate_limit_wait=60, rate_limit_abort_after=2)
        session = FakeSession([
            FakeResponse(429, headers={"Retry-After": "0"}),
            FakeResponse(200, payload={"ok": True}),
        ])
        with mock.patch.object(client, "get_session", return_value=session), \
                mock.patch.object(client.time, "sleep"):
            client.get_json("https://example.invalid/api")
        remaining, streak = client.rate_limit_status()
        self.assertEqual(streak, 0)

    def test_429_is_not_delegated_to_urllib3(self):
        self.assertNotIn(429, client.CONFIG["retry_statuses"])

    def test_urllib3_never_sleeps_for_retry_after(self):
        session = client.make_session()
        retry = session.get_adapter("https://").max_retries
        # urllib3 retries 429/503 whenever Retry-After is present, even when
        # they are not in status_forcelist; that would stall for the whole
        # penalty window. Only get_json may act on Retry-After.
        self.assertFalse(retry.respect_retry_after_header)


if __name__ == "__main__":
    unittest.main()
