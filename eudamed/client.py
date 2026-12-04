"""HTTP client with per-thread sessions, retries, backoff and 429 handling.

EUDAMED's public frontend endpoints answer HTTP 429 with a ``Retry-After``
header that can be tens of minutes, and the block is extended by further
requests.  This client therefore:

* keeps one process-wide cooldown shared by every worker thread;
* never sleeps longer than ``rate_limit_wait`` inside a single request;
* aborts the crawl after ``rate_limit_abort_after`` consecutive 429s by
  raising :class:`RateLimited`, so the caller can stop cleanly instead of
  feeding the penalty window.

Transient 5xx/timeout errors keep the old exponential backoff.
"""
import random
import threading
import time
from email.utils import parsedate_to_datetime

import requests
from requests.adapters import HTTPAdapter

try:
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover
    Retry = None

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 "
              "EUDAMED-PRRC-Crawler/1.1")

CONFIG = {
    "timeout": 60,
    "attempts": 5,
    "delay": 0.0,
    "jitter": 0.3,
    "backoff_base": 1.5,
    "backoff_max": 20.0,
    "retry_total": 2,
    "retry_backoff": 0.6,
    # 429 is handled in get_json, not by urllib3, so a Retry-After of
    # 1200 s cannot silently stall a worker for twenty minutes.
    "retry_statuses": (500, 502, 503, 504),
    "rate_limit_wait": 60.0,
    "rate_limit_abort_after": 2,
}

BASE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en",
    "Referer": "https://ec.europa.eu/tools/eudamed/",
    "Origin": "https://ec.europa.eu",
    "Connection": "keep-alive",
}


class CrawlerError(RuntimeError):
    """Any unrecoverable problem while talking to the data source."""


class RateLimited(CrawlerError):
    """The server returned 429 and asked us to back off for a long time."""

    def __init__(self, message, retry_after=None, url=None):
        super().__init__(message)
        self.retry_after = retry_after
        self.url = url


_tls = threading.local()
_rate_lock = threading.Lock()
_cooldown_until = 0.0
_limited_streak = 0


def configure(**kwargs):
    for key, value in kwargs.items():
        if value is not None:
            CONFIG[key] = value


def reset_rate_limit():
    """Forget a previous penalty window (call when a new crawl starts)."""
    global _cooldown_until, _limited_streak
    with _rate_lock:
        _cooldown_until = 0.0
        _limited_streak = 0


def rate_limit_status():
    """Return ``(seconds_remaining, consecutive_429s)`` for UI/CLI display."""
    with _rate_lock:
        return max(0.0, _cooldown_until - time.time()), _limited_streak


def _reset_streak():
    global _limited_streak
    with _rate_lock:
        _limited_streak = 0


def parse_retry_after(value):
    """Parse a Retry-After header (delta-seconds or HTTP-date) into seconds."""
    if not value:
        return None
    value = str(value).strip()
    try:
        return max(0.0, min(3600.0, float(value)))
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(value).timestamp()
        return max(0.0, min(3600.0, target - time.time()))
    except Exception:  # noqa: BLE001
        return None


def _wait_for_cooldown(url):
    with _rate_lock:
        remaining = _cooldown_until - time.time()
    if remaining <= 0:
        return
    budget = float(CONFIG.get("rate_limit_wait", 60.0))
    if remaining > budget:
        raise RateLimited(
            "EUDAMED asked to wait {:.0f}s before the next request, more than "
            "the {:.0f}s budget; stopping instead of sleeping. Re-run later to "
            "resume from the checkpoints.".format(remaining, budget),
            retry_after=round(remaining), url=url)
    time.sleep(remaining + random.uniform(0, 0.4))


def _note_429(url, retry_after):
    """Record a 429 and raise when the run should stop."""
    global _cooldown_until, _limited_streak
    wait_for = 60.0 if retry_after is None else float(retry_after)
    with _rate_lock:
        _cooldown_until = max(_cooldown_until, time.time() + wait_for)
        _limited_streak += 1
        streak = _limited_streak
        remaining = _cooldown_until - time.time()
    budget = float(CONFIG.get("rate_limit_wait", 60.0))
    abort_after = int(CONFIG.get("rate_limit_abort_after", 2))
    if streak >= abort_after:
        raise RateLimited(
            "HTTP 429 from EUDAMED (Retry-After {:.0f}s). Stopping after {} "
            "consecutive rate-limit responses: retrying in this window only "
            "extends the block. Progress is saved; re-run later to resume."
            .format(remaining, streak), retry_after=round(remaining), url=url)
    if wait_for > budget:
        raise RateLimited(
            "HTTP 429 from EUDAMED: Retry-After {:.0f}s exceeds the {:.0f}s "
            "budget. Stopping now; re-run later to resume."
            .format(wait_for, budget), retry_after=round(wait_for), url=url)


def make_session():
    session = requests.Session()
    session.headers.update(BASE_HEADERS)
    if Retry is not None:
        retry = Retry(
            total=CONFIG["retry_total"],
            connect=CONFIG["retry_total"],
            read=CONFIG["retry_total"],
            backoff_factor=CONFIG["retry_backoff"],
            status_forcelist=CONFIG["retry_statuses"],
            allowed_methods=frozenset(["GET"]),
            raise_on_status=False,
            # urllib3 retries 429/503 whenever a Retry-After header is present,
            # even if they are not in status_forcelist. That would sleep for
            # the full penalty (observed: 1,172-2,321 s) before get_json even
            # sees the response, so Retry-After is handled only in get_json.
            respect_retry_after_header=False,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=32, pool_maxsize=32)
        session.mount("https://", adapter)
    return session


def get_session():
    session = getattr(_tls, "session", None)
    if session is None:
        session = make_session()
        _tls.session = session
    return session


def reset_sessions():
    session = getattr(_tls, "session", None)
    if session is not None:
        try:
            session.close()
        except Exception:  # noqa: BLE001
            pass
    _tls.session = None


def get_json(url, params=None):
    delay = float(CONFIG.get("delay", 0.0) or 0.0)
    jitter = float(CONFIG.get("jitter", 0.0) or 0.0)
    pause = delay + (random.uniform(0, jitter) if jitter else 0.0)
    if pause > 0:
        time.sleep(pause)
    last = None
    attempts = max(1, int(CONFIG.get("attempts", 5)))
    timeout = int(CONFIG.get("timeout", 60))
    base = float(CONFIG.get("backoff_base", 1.5))
    cap = float(CONFIG.get("backoff_max", 20.0))
    for attempt in range(attempts):
        _wait_for_cooldown(url)
        try:
            response = get_session().get(url, params=params, timeout=timeout)
            if response.status_code == 200:
                try:
                    data = response.json()
                except ValueError:
                    last = "invalid JSON response"
                else:
                    _reset_streak()
                    return data
            elif response.status_code == 429:
                retry_after = parse_retry_after(response.headers.get("Retry-After"))
                _note_429(url, retry_after)  # raises when the run must stop
                last = "HTTP 429 (Retry-After {})".format(retry_after)
            else:
                last = "HTTP {} :: {}".format(response.status_code, response.text[:200])
        except RateLimited:
            raise
        except Exception as exc:  # noqa: BLE001
            last = repr(exc)
        if attempt < attempts - 1:
            time.sleep(min(cap, base ** attempt) + random.random())
    raise CrawlerError("GET {} failed after {} attempts: {}".format(
        url, attempts, last))
