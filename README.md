# EUDAMED PRRC Crawler

[中文文档 README_zh.md](README_zh.md) · [Changelog](CHANGELOG.md)

A cross-platform GUI + CLI tool that reads the **public** EUDAMED database
(European Databank on Medical Devices) and extracts, for every registered
economic operator, the **Person Responsible for Regulatory Compliance (PRRC)**
contacts — name, telephone and email — plus optional company details and a
Chinese region classification, into one Excel/CSV workbook.

> **Version 1.1 (2026-12)** — reliability release. Atomic checkpoints,
> index auto-refresh, and a 429 circuit breaker that stops instead of sleeping
> through a 20–40 minute rate-limit penalty. See [What's new](#whats-new-in-11).

> **Data-source note.** EUDAMED's public frontend endpoints are rate-limited
> for machine access; in December 2026 a 429 response explicitly asks
> automated clients to use the official
> [EUDAMED Public API](https://developer.datalake.sante.service.ec.europa.eu/api-details#api=94b9e658-d721-4b58-8d96-022c490f7a17).
> v1.1 stays on the frontend API but is deliberately polite: 6 workers by
> default, automatic stop on 429, and resumable progress. A future v2.0 will
> move the actor index to the official API (it has PRRC names but not
> contacts, so contact enrichment will stay optional).

![GUI](screenshots/gui_main.png)

## Features

- **GUI (Tkinter) and CLI**, same engine — Windows 10/11 (x64/ARM64), macOS
  (Intel/Apple Silicon), Linux, Python ≥ 3.9.
- **Scope filters**: country, actor type (manufacturer / authorised
  representative / importer / distributor / …), response language.
- **Data options**: PRRC contacts, company info (email/phone/website/address),
  Chinese region classification (华北/东北/华东/华中/华南/西南/西北).
- **One workbook**: one row per PRRC person, optional row-count splitting,
  a `Summary 统计` sheet with actor/person counts per region.
- **Resumable and crash-safe**: page-level and actor-level checkpoints; the
  index and error files are written atomically; an interrupted crawl never
  leaves a "complete" but partial index behind.
- **Self-refreshing index**: the cached actor index is revalidated after
  6 hours (`--refresh-hours`), so newly registered manufacturers appear.
- **Rate-limit aware**: a 429 stops the run with progress saved and a clear
  message; retrying immediately extends the block.
- **Language-safe caches**: `--lang de` uses its own cache scope instead of
  mixing records with the English dataset.

## Quick start (from source)

Requires Python ≥ 3.9 with Tkinter (bundled on Windows/macOS; on Debian/Ubuntu:
`sudo apt install python3-tk`).

```bash
pip install -r requirements.txt
python gui.py          # graphical interface
python cli.py --help   # command line
```

### GUI

Pick country / actor type / data options / output file, press
**▶ Start Crawl 开始抓取**. Progress and logs are live; **■ Stop** saves
progress; the next run resumes. **Rebuild Excel** re-exports from the local
cache without any network access.

### CLI examples

```bash
# All Chinese manufacturers + PRRC, region-classified Excel
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx

# Same, plus company contact/address fields
python cli.py --country CN --region --company --output out.xlsx

# All countries, authorised representatives, CSV split every 1500 rows
python cli.py --country "" --actor-type refdata.actor-type.authorised-representative \
              --format csv --split 1500 --output out.csv

# Force a full index refresh (ignore the 6h cache)
python cli.py --country CN --refresh-hours 0 --output out.xlsx

# Rebuild the Excel from cached data, no network
python cli.py --skip-crawl --region --output out.xlsx
```

## Output format

One row per PRRC person, grouped by actor (sorted by region → province → SRN
when region classification is on):

| Region 区域 | Province 省份 | City 城市 | Actor ID / SRN | Name 厂商名称 | Person # | PRRC name | Telephone | Email |
|---|---|---|---|---|---|---|---|---|
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 1 | San Zhang | +86-574-… | prrc@example.com |
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 2 | Si Li | +86-574-… | qa@example.com |

Actors without a published PRRC get a single row marked `(no PRRC listed)`;
actors whose detail was not fetched are marked `(not fetched)`. A second sheet
`Summary 统计` aggregates actors and persons per region.

## How it works

The tool reproduces the calls of the EUDAMED Angular frontend:

| Purpose | Request |
|---|---|
| Actor search | `GET /tools/eudamed/api/eos?page=…&pageSize=…&languageIso2Code=en&actorTypeCode=…&countryIso2Code=…` |
| Actor detail | `GET /tools/eudamed/api/actors/{uuid}/publicInformation?languageIso2Code=en` |

The search endpoint caps a page at **300 rows** but still reports `totalPages`
from the requested size; v1.1 clamps `pageSize` to 300 and validates
`totalPages × fetched rows` against `totalElements`. Actor details supply the
PRRC email/telephone that the official Public API does not expose.

## Rate limits and responsible use

EUDAMED answers bursts with `HTTP 429` and a `Retry-After` header that can be
tens of minutes; the block is extended by further requests. v1.1 therefore:

- defaults to **6 detail workers / 4 index workers** and adds jitter;
- treats a `Retry-After` longer than 60 s as a stop condition;
- aborts after **two consecutive 429s**, preserving checkpoints;
- never retries 429 through `urllib3` (which would sleep for the whole
  `Retry-After` window).

A full Chinese crawl is ≈ 7,800 requests and may need to be spread over
several sessions; re-running the same command resumes. If you only need the
actor universe (company data + PRRC names), the official Public API returns it
in about **9 requests** — see
[docs/TECHNICAL.md](docs/TECHNICAL.md).

Please keep concurrency modest and comply with the source site's terms and
applicable data-protection law.

## What's new in 1.1

- **Fixed** an interrupted index crawl writing a partial `actors_index.json`
  that later runs trusted forever.
- **Fixed** the index never refreshing, so newly registered actors were
  invisible.
- **Fixed** `pageSize > 300` silently dropping actors.
- **Fixed** ambiguous city names (Suzhou/Fuzhou/Taizhou/Yichun) and foreign
  postal codes being mapped to Chinese provinces.
- **Fixed** typing a custom country code in the GUI silently falling back
  to CN.
- **Added** a 429 circuit breaker, atomic checkpoint writes, index metadata
  with TTL, `--refresh-hours`, `--max-pages`, offline `--skip-crawl`, proper
  SIGINT handling and exit codes.
- **Added** 33 unit tests (`python -m unittest discover -s tests -t .`).

See [CHANGELOG.md](CHANGELOG.md) for the full list.

## Prebuilt binaries

GitHub Releases ship single-file executables: `windows-x64`, `windows-arm64`,
`macos-x64`, `macos-arm64`, `linux-x64`, built by GitHub Actions on every
`v*` tag.

## Documentation

- [Usage guide (EN)](docs/USAGE.md) · [使用说明 (中文)](docs/USAGE_zh.md)
- [Technical notes (API, resume, rate limits)](docs/TECHNICAL.md)
- [Publishing guide](docs/PUBLISHING.md)
- [Changelog](CHANGELOG.md)

## Legal & etiquette

EUDAMED public data is published by the European Commission for transparency
purposes. This tool only reads publicly available pages/APIs, identifies
itself with a custom User-Agent, backs off on server errors, and stores
results locally. You are responsible for complying with the source site's
terms of use and applicable data-protection law. PRRC names, emails and phone
numbers are personal data: use them only for legitimate regulatory purposes,
do not redistribute the extracted dataset, and delete local copies when no
longer needed.

## License

MIT — see [LICENSE](LICENSE).
