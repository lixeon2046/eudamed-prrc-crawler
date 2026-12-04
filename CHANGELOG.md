# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/).

## [1.1.0] — 2026-12-04

Reliability release: fixes silent data loss, adds index refresh and 429
handling, and puts the project under automated tests.

### Added

- **429 circuit breaker** (`eudamed/client.py`): a process-wide cooldown shared
  by all workers, `Retry-After` parsing, and an abort after two consecutive
  429s instead of sleeping for up to an hour.
- **Index metadata + TTL** (`index_meta*.json`): `fetched_at`, `total_pages`,
  `page_size`, `lang` and `complete`; the index is revalidated after
  `--refresh-hours` (default 6) so newly registered actors appear.
- **Page timestamps** in `index_pages*.jsonl`, so an interrupted crawl resumes
  from fresh pages while a deliberate refresh refetches everything.
- **Atomic writes** for `actors_index*.json`, `index_meta*.json` and
  `detail_errors*.json` (temp file + `os.replace`), with `fsync` on checkpoints.
- **Offline rebuild**: `--skip-crawl` and the GUI "Rebuild Excel" button load
  the cached index without any network access.
- **New CLI flags**: `--version`, `--refresh-hours`, `--max-pages`.
- **Exit codes**: `0` success, `1` no data, `2` completed with errors,
  `3` rate-limited/aborted, `130` interrupted.
- **SIGINT handling**: first Ctrl+C stops gracefully, second forces exit.
- **Test suite**: 33 `unittest` tests for classify, export, client, crawler
  and API (run with `python -m unittest discover -s tests -t .`).
- `CHANGELOG.md`, `tests/__init__.py`, and pytest to `requirements-dev.txt`.

### Changed

- Default concurrency: 12 → **6 detail workers**, 6 → 4 index workers, plus
  0–300 ms jitter; default retry attempts 6 → 5.
- `--page-size` is clamped to **300** (the server's real row cap) with a
  completeness check against `totalElements`.
- Region classification is enabled **only for CN** (HK/MO handled explicitly);
  other countries are reported as `Overseas` instead of being mapped through a
  Chinese postal prefix.
- Cache scope now includes a non-English `--lang`, so translated runs do not
  reuse the English checkpoint.
- GUI country/actor-type inputs resolve typed text and reject unknown values
  instead of silently falling back to CN.
- About dialog reads the version from `eudamed.__version__`.

### Fixed

- Interrupting the index phase wrote a partial `actors_index.json`; later runs
  loaded it as if complete and permanently missed actors.
- A cached index was never refreshed, contradicting the documented weekly
  refresh behaviour.
- `pageSize > 300` silently truncated the actor set (e.g. 1000 → 2,400 of
  7,715 actors).
- Ambiguous city keys (`Suzhou`, `Fuzhou`, `Taizhou`, `Yichun`) were overwritten
  by the later dict entry, mapping Suzhou → Anhui and Fuzhou → Jiangxi.
- Five-digit foreign postal codes were treated as Chinese prefixes
  (Berlin `10115` → Beijing).
- GUI typed country codes returned `current() == -1` and fell back to CN.
- `--limit` still fetched the entire index; `--max-pages` now supports quick
  tests without caching a partial index.
- `Summary 统计` counted actors via `person_no` heuristics; it now counts
  distinct SRNs and reports persons separately.
- Detail errors are written atomically and surfaced in the CLI exit code.

### Removed

- `429` from `urllib3`'s `status_forcelist` (it silently slept through
  `Retry-After`); 429 is now handled explicitly.

## [1.0.0] — 2026-09-16

Initial release: Tkinter GUI + CLI, resumable actor index/detail crawl,
Chinese region classification, Excel/CSV export with splitting, five-platform
PyInstaller build.
