"""HTTP client with per-thread sessions, retries and adaptive backoff."""
import random
import threading
import time

import requests
from requests.adapters import HTTPAdapter

try:
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover
    Retry = None

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 "
              "EUDAMED-PRRC-Crawler/1.0")

CONFIG = {
    "timeout": 60,
    "attempts": 6,
    "delay": 0.0,
    "backoff_base": 1.5,
    "backoff_max": 20.0,
    "retry_total": 3,
    "retry_backoff": 0.6,
    "retry_statuses": (429, 500, 502, 503, 504),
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
    pass


_tls = threading.local()


def configure(**kwargs):
    for k, v in kwargs.items():
        if v is not None:
            CONFIG[k] = v


def make_session():
    s = requests.Session()
    s.headers.update(BASE_HEADERS)
    if Retry is not None:
        retry = Retry(
            total=CONFIG["retry_total"],
            connect=CONFIG["retry_total"],
            read=CONFIG["retry_total"],
            backoff_factor=CONFIG["retry_backoff"],
            status_forcelist=CONFIG["retry_statuses"],
            allowed_methods=frozenset(["GET"]),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=64, pool_maxsize=64)
        s.mount("https://", adapter)
    return s


def get_session():
    s = getattr(_tls, "session", None)
    if s is None:
        s = make_session()
        _tls.session = s
    return s


def reset_sessions():
    s = getattr(_tls, "session", None)
    if s is not None:
        try:
            s.close()
        except Exception:
            pass
    _tls.session = None


def get_json(url, params=None):
    delay = CONFIG.get("delay", 0.0)
    if delay:
        time.sleep(delay)
    last = None
    attempts = int(CONFIG.get("attempts", 6))
    timeout = int(CONFIG.get("timeout", 60))
    base = float(CONFIG.get("backoff_base", 1.5))
    cap = float(CONFIG.get("backoff_max", 20.0))
    for i in range(attempts):
        try:
            r = get_session().get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    last = "invalid JSON response"
            else:
                last = "HTTP {} :: {}".format(r.status_code, r.text[:200])
        except Exception as e:  # noqa: BLE001
            last = repr(e)
        time.sleep(min(cap, (base ** i) + random.random()))
    raise CrawlerError("GET {} failed after {} attempts: {}".format(url, attempts, last))
