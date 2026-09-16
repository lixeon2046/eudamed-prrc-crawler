# Usage Guide (English)

## 1. Install

### Option A — prebuilt binary (recommended for end users)

Download the archive for your platform from **GitHub Releases** and unpack:

| Platform | File |
|---|---|
| Windows 11/10 x64 | `EUDAMED-PRRC-Crawler_windows-x64.zip` |
| Windows 11 ARM64 | `EUDAMED-PRRC-Crawler_windows-arm64.zip` |
| macOS Intel | `EUDAMED-PRRC-Crawler_macos-x64.zip` |
| macOS Apple Silicon | `EUDAMED-PRRC-Crawler_macos-arm64.zip` |
| Linux x64 | `EUDAMED-PRRC-Crawler_linux-x64.zip` |

Run `EUDAMED-PRRC-Crawler` (double-click on Windows/macOS,
`./EUDAMED-PRRC-Crawler` on Linux). On first macOS launch, right-click → Open
(the binary is not notarized).

### Option B — from source

```bash
git clone https://github.com/<your-account>/eudamed-prrc-crawler.git
cd eudamed-prrc-crawler
python -m pip install -r requirements.txt
python gui.py        # GUI
# or
python cli.py --help # CLI
```

Linux without Tkinter: `sudo apt install python3-tk` (Debian/Ubuntu) or
`sudo dnf install python3-tkinter` (Fedora).

## 2. GUI walkthrough

1. **Search Filters** — choose *Country* (default `CN - China`; pick
   "(All countries)" for a global crawl) and *Actor Type*
   (Manufacturer, Authorised Representative, Importer, Distributor, …).
   Lists are loaded live from EUDAMED reference data when reachable.
2. **Data to Extract** — tick what you need:
   - *PRRC contacts* (always on): name / telephone / email of every
     Person Responsible for Regulatory Compliance.
   - *Company info*: company email, phone, website, registered address,
     EORI/VAT/trade-register numbers.
   - *Region classification*: adds Region/Province/City columns and a summary
     sheet (meaningful for `CN`; auto-disabled for other countries).
3. **Output** — Excel (`.xlsx`) or CSV; target file path; optional
   *Split every N rows* (0 = one single file; e.g. 1500 produces
   `out_part01.xlsx`, `out_part02.xlsx`, …).
4. **Network** — tune for your connection:
   - *Workers*: parallel requests (default 12; EUDAMED tolerates ~12–20;
     lower it if you see many retries, raise it on fast lines).
   - *Delay/req*: polite pause before every request (0 = none).
   - *Timeout / Retries*: per-request timeout and retry attempts.
5. Press **▶ Start Crawl**. The progress bar shows
   `phase: done/total (rate, eta)`. The log shows every phase.
6. **■ Stop** cancels gracefully — everything already fetched is kept in
   `data/`, so the next **Start** resumes where it stopped.
7. **Rebuild Excel** re-exports from the local cache without any network
   access (useful to change format/split/region options afterwards).
8. **Open Folder** opens the `data/` checkpoint directory.

Settings are remembered in `data/gui_settings.json`.

## 3. CLI reference

```
python cli.py [options]

--country CN            ISO2 code; empty string = all countries
--actor-type CODE       e.g. refdata.actor-type.manufacturer (default)
--lang en               response language
--page-size 100         search page size (server max 100)
--index-workers 6       parallelism for the search pages
--workers 12            parallelism for actor details
--delay 0.0             seconds to sleep before each request
--timeout 60            per-request timeout (s)
--attempts 6            retry attempts per request
--limit N               only first N actors (testing)
--company               also fetch company-level fields
--region                add Chinese region/province/city columns + summary
--format xlsx|csv       output format
--split N               split output every N rows (0 = single file)
--output PATH           output file path
--skip-crawl            rebuild output from cached data (offline)
--data-dir DIR          checkpoint directory (default ./data)
-q                      quiet
```

Exit code 0 on success. Checkpoints live in `--data-dir`
(default `./data`): `index_pages*.jsonl`, `actors_index*.json`,
`actors_detail*.jsonl`. Delete them to force a full re-crawl.

## 4. Typical workflows

**One-off country report (Excel, region-classified):**

```bash
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx
```

**Weekly refresh:** just re-run the same command — the index is re-checked
and only new/changed actors are fetched.

**Slow or unstable network:**

```bash
python cli.py --workers 6 --delay 0.5 --timeout 90 --attempts 8
```

**Interrupted run:** re-run the identical command; it resumes automatically.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| Many `HTTP 500/502` at start | EUDAMED rate-limits bursts; lower `--workers` / GUI *Workers* and add `--delay` |
| GUI window blank on Linux | `sudo apt install python3-tk` |
| `UnicodeEncodeError` in Windows console | harmless (console codepage); Excel output is always correct UTF-8 |
| Want a clean re-crawl | delete `data/` (or use a different `--data-dir`) |
| Antivirus flags the packed exe | expected for PyInstaller one-file builds; use the source install or sign the binary |
