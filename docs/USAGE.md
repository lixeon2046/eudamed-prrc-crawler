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
   "(All countries)" for a global crawl) and *Actor Type*. Lists are loaded
   live from EUDAMED reference data when reachable; you can also type a
   two-letter ISO code (e.g. `PL`) or a `refdata.actor-type.*` code. Unknown
   values are rejected instead of silently falling back to CN.
2. **Data to Extract** — tick what you need:
   - *PRRC contacts* (always on): name / telephone / email.
   - *Company info*: company email, phone, website, address.
   - *Region classification*: adds Region/Province/City columns and a summary
     sheet. It is **China-only**; it turns itself off for other countries.
3. **Output** — Excel or CSV; target path; optional *Split every N rows*
   (0 = one file; e.g. 1500 produces `out_part01.xlsx`, …).
4. **Network** — defaults are deliberately modest:
   - *Workers*: 6 (index workers are half of this). Raise only if you see no
     retries; EUDAMED rate-limits bursts.
   - *Delay/req*: polite pause before every request.
   - *Timeout / Retries*: per-request timeout and attempts for 5xx/timeouts.
5. Press **▶ Start Crawl**. The progress bar shows `phase: done/total (rate,
   eta)`.
6. **■ Stop** cancels gracefully — everything already fetched stays in
   `data/`, and the index is not marked complete. The next **Start** resumes.
7. **Rebuild Excel** re-exports from the local cache **without network access**
   (useful to change format/split/region after a crawl, or after a 429).
8. **Open Folder** opens the `data/` checkpoint directory.

Settings are remembered in `data/gui_settings.json`.

### When EUDAMED rate-limits you (HTTP 429)

The GUI shows **Rate limited 被限流**, keeps the checkpoints, and asks you to
wait a few minutes. Do not press Start repeatedly: every request inside the
penalty window extends it (observed: 83 s → 1,172 s → 2,321 s). Wait, then
resume; already-fetched pages and actors are reused.

## 3. CLI reference

```
python cli.py [options]

--country CN            ISO2 code; empty string = all countries
--actor-type CODE       e.g. refdata.actor-type.manufacturer (default)
--lang en               response language (non-en runs use a separate cache)
--page-size 100         search page size, clamped to 300 (server cap)
--index-workers 4       parallelism for search pages
--workers 6             parallelism for actor details
--delay 0.0             seconds to sleep before each request
--timeout 60            per-request timeout (s)
--attempts 5            attempts for 5xx/timeout errors
--refresh-hours 6       revalidate the index after N hours (0 = always)
--limit N               only first N actors (testing)
--max-pages N           only first N index pages (testing; not cached complete)
--company               also fetch company-level fields
--region                add Chinese region/province/city + summary sheet
--format xlsx|csv       output format
--split N               split output every N rows (0 = single file)
--output PATH           output file path
--skip-crawl            rebuild output from cached data (offline)
--data-dir DIR          checkpoint directory (default ./data)
-q, --quiet             only errors
--version               print version
```

**Exit codes**

| Code | Meaning |
|---:|---|
| 0 | success |
| 1 | no actors/data to export |
| 2 | completed with detail errors (or crawl error) |
| 3 | rate-limited / aborted (progress saved) |
| 130 | interrupted (Ctrl+C) |

Checkpoints live in `--data-dir` (default `./data`): `index_pages*.jsonl`,
`actors_index*.json`, `index_meta*.json`, `actors_detail*.jsonl`.
Delete them to force a full re-crawl.

## 4. Typical workflows

**One-off country report (Excel, region-classified):**

```bash
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx
```

**Refresh an existing dataset:** re-run the same command. The index is
revalidated after 6 hours; older pages are refetched automatically and only
missing actor details are fetched.

**Force a full refresh:** `--refresh-hours 0`.

**Quick test without a full index:** `--max-pages 2 --limit 20` (the partial
index is not cached as complete).

**Rebuild offline:** `--skip-crawl`.

**Slow or unstable network:** `--workers 4 --delay 0.5 --timeout 90`.

**Interrupted / rate-limited run:** re-run the identical command later; it
resumes from the checkpoints.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `HTTP 429` / “Rate limited” | Wait several minutes, then re-run the same command. Do not retry immediately — it extends the block. |
| Many `HTTP 500/502` | Lower `--workers`, add `--delay`. |
| GUI window blank on Linux | `sudo apt install python3-tk`. |
| `UnicodeEncodeError` in Windows console | Harmless (console codepage); Excel/CSV output is UTF-8. |
| Want a clean re-crawl | Delete `data/` or use a different `--data-dir`. |
| Antivirus flags the packed exe | Expected for PyInstaller one-file builds; use the source install or sign the binary. |
| “No cached index” with `--skip-crawl` | Run once without `--skip-crawl` first. |
