# EUDAMED PRRC Crawler

[中文文档 README_zh.md](README_zh.md)

A cross-platform tool (GUI + CLI) that crawls the **public** EUDAMED database
(European Databank on Medical Devices, `ec.europa.eu/tools/eudamed`) and extracts,
for every registered economic operator (e.g. all Chinese manufacturers), the
**Person Responsible for Regulatory Compliance (PRRC)** contacts:
name, telephone and email — plus optional company info and Chinese region
classification — exported to a single Excel / CSV file.

> No login, no API key. Uses only EUDAMED's public search endpoints.
> Please crawl responsibly: keep concurrency modest (default 12 workers).

![GUI](screenshots/gui_main.png)

## Features

- **GUI** (Tkinter) and **CLI**, same engine — runs on
  **Windows 11 (x64 / ARM64), macOS (Intel / Apple Silicon), Linux**
- Selectable crawl scope: country, actor type (manufacturer / authorised
  representative / importer / distributor / …), language
- Selectable data: PRRC contacts, company info (email/phone/website/address),
  China region classification (华北/东北/华东/华中/华南/西南/西北)
- Output: **one Excel** (or CSV), optional row-count splitting (`_part01…`)
- **Resumable**: checkpoints in `data/` — stop and restart any time, only the
  missing actors are re-fetched
- Network-friendly: configurable workers / delay / timeout / retries,
  automatic backoff on 429/5xx and connection resets
- Region summary sheet (actors & persons per region) for Chinese datasets

## Quick start (no install, from source)

Requires Python ≥ 3.9 (Tkinter included on Windows/macOS; on Debian/Ubuntu:
`sudo apt install python3-tk`).

```bash
pip install -r requirements.txt

python gui.py          # graphical interface
python cli.py --help   # command line
```

### GUI

```bash
python gui.py
```

Pick country / actor type / data options / output file, press
**▶ Start Crawl 开始抓取**. Progress and logs appear live; **■ Stop** saves
progress so the next run resumes.

![GUI running](screenshots/gui_running.png)

### CLI examples

```bash
# All Chinese manufacturers + PRRC, region-classified Excel
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx

# Same, but also company contact/address fields
python cli.py --country CN --region --company --output out.xlsx

# All countries, authorised representatives, CSV split every 1500 rows
python cli.py --country "" --actor-type refdata.actor-type.authorised-representative \
              --format csv --split 1500 --output out.csv

# Rebuild the Excel from cached data without touching the network
python cli.py --skip-crawl --region --output out.xlsx
```

## Prebuilt binaries

GitHub Releases ship single-file executables:
`windows-x64`, `windows-arm64`, `macos-x64`, `macos-arm64`, `linux-x64`
(built automatically by GitHub Actions on every `v*` tag — see
`.github/workflows/build.yml`).

## Output format

One row per PRRC person, grouped by actor (sorted by region → province → SRN
when region classification is on):

| Region 区域 | Province 省份 | City 城市 | Actor ID / SRN | Name 厂商名称 | Person # | PRRC name | Telephone | Email |
|---|---|---|---|---|---|---|---|---|
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 1 | San Zhang | +86-574-… | prrc@example.com |
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 2 | Si Li | +86-574-… | qa@example.com |

Actors without a published PRRC get a single row marked `(no PRRC listed)`;
a second sheet `Summary 统计` aggregates counts per region.

## Documentation

- [Usage guide (EN)](docs/USAGE.md) · [使用说明 (中文)](docs/USAGE_zh.md)
- [Technical notes (API reverse-engineering, resume, rate limits)](docs/TECHNICAL.md)
- [Publishing guide](docs/PUBLISHING.md)

## Legal & etiquette

EUDAMED public data is published by the European Commission for transparency
purposes. This tool only reads publicly available pages/APIs, identifies
itself with a custom User-Agent, honours server errors with exponential
backoff, and stores results locally. You are responsible for complying with
the terms of use of the source site and with applicable data-protection law
(the extracted contacts are business contact data published for regulatory
transparency).

## License

MIT — see [LICENSE](LICENSE).
