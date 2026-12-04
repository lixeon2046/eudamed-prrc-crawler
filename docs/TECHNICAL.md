# Technical Notes 技术说明

Bilingual: each section is given in English then Chinese. 每节先英文后中文。
Updated for v1.1 (2026-12). 已按 v1.1（2026-12）更新。

## 1. Data source / 数据来源

EUDAMED (European Databank on Medical Devices) public frontend:
`https://ec.europa.eu/tools/eudamed/` — an Angular SPA. The SPA talks to a
public JSON REST API; this tool reproduces those calls directly (no browser,
no login, no API key).

EUDAMED（欧盟医疗器械数据库）公开前端为 Angular 单页应用，其数据来自公开 JSON
REST 接口。本工具直接复现这些调用（无需浏览器、登录或密钥）。

Since 2026 there is also an official **Public API** on the SANTE Data Platform:
`https://api.datalake.sante.service.ec.europa.eu/eudamed` (no authentication,
`api-version=v1.0`, `format=json`, synced every 2 hours). It exposes actor
records — including **PRRC names** — but **not PRRC email/telephone**. v1.1
still uses the frontend endpoints for both index and detail; a future v2.0 can
use the official API for the index and keep contact enrichment optional.

2026 年起另有官方 **Public API**：`https://api.datalake.sante.service.ec.europa.eu/eudamed`
（无需认证，`api-version=v1.0`，`format=json`，每 2 小时同步）。它提供 actor
记录（含 **PRRC 姓名**），但**不含 PRRC 邮箱/电话**。v1.1 仍用前端接口抓索引与
详情；未来 v2.0 可用官方 API 做索引，联系人增强保持可选。

### Endpoints / 接口

| Purpose | Request |
|---|---|
| Actor search 搜索 | `GET /tools/eudamed/api/eos?page={i}&pageSize={n}&size={n}&sort=srn,asc&sort=versionNumber,DESC&actorTypeCode={code}&countryIso2Code={iso}&languageIso2Code={lang}` |
| Actor detail 详情 | `GET /tools/eudamed/api/actors/{uuid}/publicInformation?languageIso2Code={lang}` |
| Actor types 类型字典 | `GET /tools/eudamed/api/referenceValues?typeCode=ACTOR_TYPE&sort=displayOrder&languageIso2Code={lang}` |
| Countries 国家字典 | `GET /tools/eudamed/api/countries?languageIso2Code={lang}` |

**Critical quirk:** every request MUST carry `languageIso2Code`
(the frontend adds it via an HTTP interceptor). Without it the API answers
`HTTP 500 INTERNAL_SERVER_ERROR` with an empty message — this is the single
most common failure when re-implementing these calls.

**关键细节：** 所有请求必须带 `languageIso2Code`（前端通过拦截器统一添加），
否则接口返回 500 且无错误信息——自行实现时最常见的坑。

### Payloads / 响应结构

Search page → Spring-Page JSON:
`{content:[{uuid, srn, name, names, actorType, countryIso2Code, cityName,
postalZone, geographicalAddress, versionNumber, latestVersion, ...}],
totalElements, totalPages, last, ...}`

Detail → `{actorDataPublicView:{... regulatoryComplianceResponsibles:[
{firstName, familyName, telephone, electronicMail, position, ...}],
electronicMail, telephone, website, actorAddress, eori,
europeanVatNumber, tradeRegister, ...}, importers:[...], ...}`

`regulatoryComplianceResponsibles` is the PRRC list (one actor may publish
several persons). 一个厂商可公示多位合规负责人。

Note: in 2026-12 the PRRC `position` field is a long list of MDR
responsibilities, not a job title. 2026-12 起 `position` 是职责条款长文本，
不再是职位名。

## 2. Server behaviour, page cap and rate limits / 服务器行为、分页上限与限流

Observed from production (2026-12):

- `pageSize` is **capped at 300 rows**, but `totalPages` is computed from the
  requested size. Asking for 1000 returns 8 pages × 300 rows = 2,400 rows and
  silently drops the rest. v1.1 clamps to 300, refuses to write an index when
  pages are missing, and warns when the deduplicated actor count is materially
  below `totalElements`.
- A burst of requests is answered with `HTTP 429` and a `Retry-After` header.
  During testing, ~30 rapid requests (including several 300–1000-row pages)
  triggered a block whose `Retry-After` grew from 83 s to **2,321 s
  (~39 min)**; further requests during the window extended it. The 429 body
  asks automated clients to use the official Public API.
- Single-request latency from Asia: 3–10 s (gzip-compressed bodies).
- Transient `500/502/503` are retried with exponential backoff; 429 is **not**
  retried by urllib3 in v1.1 (that would sleep for the whole `Retry-After`).

Defaults: 4 index workers, 6 detail workers, 5 attempts, 60 s timeout.
A full Chinese crawl is ≈ 7,800 requests and may need several sessions.

2026-12 生产环境观测：

- `pageSize` **最多 300 行**，但 `totalPages` 按请求值计算；请求 1000 会返回
  8 页 × 300 行 = 2,400 行，其余静默丢失。v1.1 将 pageSize 钳制到 300，
  缺页时拒绝写索引，并在去重后 actor 数明显少于 `totalElements` 时告警。
- 突发请求返回 `HTTP 429` 和 `Retry-After`。测试中约 30 次快速请求（含多次
  300–1000 行的大分页）触发封禁，`Retry-After` 从 83 秒升到 **2,321 秒
  （约 39 分钟）**，封禁期内继续请求会延长窗口。429 响应明确要求自动化客户端
  改用官方 Public API。
- 亚洲地区单请求延迟 3–10 秒。
- 瞬时 `500/502/503` 指数退避重试；v1.1 不再让 urllib3 重试 429
  （否则会静默睡完整个 `Retry-After`）。

默认 4 个索引并发、6 个详情并发、5 次尝试、60 秒超时。
中国全量约 7,800 次请求，可能需要分多次运行。

## 3. Resume, atomic checkpoints and refresh / 断点、原子写入与刷新

All state lives in `data/` (per query scope suffix, e.g. `CN_manufacturer`):

| File | Content |
|---|---|
| `index_pages[_scope].jsonl` | one line per fetched search page: `{page, rows, ts}` — page-level resume |
| `actors_index[_scope].json` | merged, deduplicated actor index (atomic write) |
| `index_meta[_scope].json` | `fetched_at`, `total_elements`, `total_pages`, `page_size`, `lang`, `complete` |
| `actors_detail[_scope].jsonl` | one line per fetched actor detail — actor-level resume |
| `detail_errors[_scope].json` | actors that exhausted retries (atomic write) |
| `gui_settings.json` | GUI preferences |

Rules in v1.1:

1. A complete index is used only when `meta.complete` is true, the query
   (`page_size`, `lang`) matches, and it is younger than `--refresh-hours`
   (default 6 h).
2. A complete-but-stale index is refreshed **page by page**: page 0 is fetched,
   `totalElements` compared, then all stale pages are refetched.
3. An interrupted crawl (no meta, or `complete=false`) resumes from the page
   cache; pages fetched within the refresh window are reused.
4. If the crawl is stopped, `actors_index.json` is **not** written. A later run
   continues from the page cache.
5. All JSON files are written through a temp file + `os.replace`; a crash
   cannot leave a truncated index.
6. Cache scope includes a non-English `lang` (`..._de`), so languages never mix.

所有状态保存在 `data/`（按查询范围加后缀，如 `CN_manufacturer`）：

| 文件 | 内容 |
|---|---|
| `index_pages[_scope].jsonl` | 每行一个搜索页：`{page, rows, ts}`，页面级续传 |
| `actors_index[_scope].json` | 合并去重后的 actor 索引（原子写入） |
| `index_meta[_scope].json` | `fetched_at`、`total_elements`、`total_pages`、`page_size`、`lang`、`complete` |
| `actors_detail[_scope].jsonl` | 每行一个 actor 详情，actor 级续传 |
| `detail_errors[_scope].json` | 重试耗尽的 actor（原子写入） |
| `gui_settings.json` | GUI 设置 |

v1.1 规则：

1. 只有 `meta.complete` 为真、查询参数（`page_size`/`lang`）一致、且未超过
   `--refresh-hours`（默认 6 小时）的索引才会被直接使用。
2. 完整但过期的索引会**逐页刷新**：先取第 0 页比对 `totalElements`，再重取
   所有过期页。
3. 中断的抓取（无 meta 或 `complete=false`）从页面缓存续传；刷新窗口内抓过的
   页面直接复用。
4. 停止时**不写** `actors_index.json`，下次从页面缓存继续。
5. 所有 JSON 先写临时文件再 `os.replace`，崩溃不会留下截断的索引。
6. 非英文 `lang` 使用独立缓存后缀（`..._de`），不会混语言。

## 4. Region classification / 中国区域分类

Deterministic mapping, no external service:

1. **Postal code** (exactly 6 digits) → province (e.g. `51xxxx/52xxxx` →
   Guangdong, `25–27` → Shandong, `999077` → Hong Kong).
2. Fallbacks: English province keywords (`Zhejiang Province`), spaced pinyin
   (`SHAN DONG`), unambiguous city dictionary.
3. **Ambiguous cities** (`Suzhou`, `Taizhou`, `Fuzhou`, `Yichun`) are only
   resolved by postal code; without one they are `Unknown` rather than a wrong
   province (v1.0 mapped Suzhou → Anhui and Fuzhou → Jiangxi).
4. Foreign addresses/countries → `Overseas 境外`; a five-digit ZIP is never
   treated as a Chinese postal prefix. Region classification is enabled only
   for CN (HK/MO mapped explicitly); other countries are `Overseas`.
5. Anything else → `未知? Unknown` with the best available hint in the City
   column.

Regions follow the national standard division: 华北/东北/华东/华中/华南/西南/西北
(+ Overseas/Unknown). Output is sorted region → province → SRN and a
`Summary 统计` sheet aggregates distinct actors and PRRC persons per region.

确定性映射，不依赖外部服务：

1. **邮编**（严格 6 位）→ 省份（如 `51xxxx/52xxxx` → 广东，`25–27` → 山东，
   `999077` → 香港）。
2. 回退：英文省名关键词、带空格拼音、无歧义城市字典。
3. **重名城市**（苏州、泰州、福州、宜春）只靠邮编消歧；没有邮编时标
   `Unknown`，不再猜错省份（v1.0 会把苏州判成安徽、福州判成江西）。
4. 境外地址/国家 → `Overseas 境外`；5 位邮编不再当作中国邮编前缀。
   区域分类仅对中国启用（港澳单独映射），其他国家统一为 `Overseas`。
5. 其余标 `未知?`，城市列保留可推断信息。

## 5. Packaging / 打包

`gui.py` is frozen with PyInstaller (`--onefile --windowed`) by
`.github/workflows/build.yml` on 5 runners:
`windows-latest` (x64), `windows-11-arm` (ARM64), `macos-15-intel` (x64),
`macos-14` (ARM64), `ubuntu-latest` (x64). Artifacts are attached to the
GitHub Release created for each `v*` tag. Unit tests live in `tests/` and run locally with `python -m unittest discover -s tests -t .`.

GitHub Actions 在 5 种运行器上用 PyInstaller 构建单文件可执行程序，
打 `v*` 标签时自动发布到 Release；单元测试在本地运行（`python -m unittest discover -s tests -t .`）。

## 6. Project layout / 目录结构

```
eudamed/            library 库
  client.py         sessions, retries, 429 cooldown 会话/重试/限流冷却
  api.py            endpoints + payload extractors 接口与字段提取
  crawler.py        orchestration, checkpoints, refresh 编排/断点/刷新
  classify.py       postal/city → province → region 区域分类
  export.py         Excel/CSV writers, splitting, summary sheet 导出
gui.py              Tkinter GUI 图形界面
cli.py              command line 命令行
tests/              unittest suite 单元测试（33 个）
tools/              screenshot helper 截图工具
docs/               usage & technical docs 文档
.github/workflows/  release builds 自动构建
CHANGELOG.md        release notes 更新日志
```

## 7. Known limits / 已知限制

- The frontend endpoints are undocumented and rate-limited; a long crawl may
  need several sessions. 前端接口非正式公开且限流，长任务可能需多次续跑。
- The official Public API has PRRC names but no PRRC contacts; contact
  coverage depends on the frontend detail endpoint. 官方 API 无 PRRC 联系方式。
- `data/` contains personal data (names, emails, phones); delete it when no
  longer needed. `data/` 含个人数据，用完请删除。
