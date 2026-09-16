# Technical Notes 技术说明

Bilingual: each section is given in English then Chinese. 每节先英文后中文。

## 1. Data source / 数据来源

EUDAMED (European Databank on Medical Devices) public frontend:
`https://ec.europa.eu/tools/eudamed/` — an Angular SPA. The SPA talks to a
public JSON REST API; this tool reproduces those calls directly (no browser,
no login, no API key).

EUDAMED（欧盟医疗器械数据库）公开前端为 Angular 单页应用，其数据来自公开 JSON
REST 接口。本工具直接复现这些调用（无需浏览器、登录或密钥）。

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

## 2. Server behaviour & politeness / 服务器行为与礼貌策略

Observed from production (2026-09):

- `pageSize` above 100 → `HTTP 500` (server-side cap). 分页上限 100。
- Per-IP concurrency: ~12–20 simultaneous connections are served; beyond
  that the edge closes connections (`RemoteDisconnected`). Retries recover
  them, but throughput saturates — more workers ≠ faster.
  单 IP 并发约 12–20；超出会被直接断连（重试可恢复，但吞吐不再提升）。
- Single-request latency from Asia: 3–10 s (gzip-compressed ~8–75 KB bodies).
  亚洲地区单请求 3–10 秒（gzip 压缩后 8–75 KB）。
- Transient `500/502/503` under load → exponential backoff
  (`urllib3.Retry` + application-level retries, `backoff 1.5^i`, cap 20 s).
  瞬时 5xx 采用指数退避重试。

Defaults (12 detail workers, 6 index workers) complete the full Chinese
manufacturer set (≈7.4k actors ≈ 7.5k requests) in ~35–45 min.
默认参数下约 7445 家厂商（约 7500 次请求）耗时 35–45 分钟。

## 3. Resume / checkpoint design / 断点续传设计

All state lives in `data/` (per query scope suffix, e.g. `CN_manufacturer`):

| File | Content |
|---|---|
| `index_pages[_scope].jsonl` | one line per fetched search page (`{page, rows}`) — page-level resume |
| `actors_index[_scope].json` | merged dedup actor index (written when all pages known) |
| `actors_detail[_scope].jsonl` | one line per fetched actor detail — actor-level resume |
| `detail_errors[_scope].json` | actors that exhausted retries (re-run to retry) |
| `gui_settings.json` | GUI preferences |

Re-running always: loads page cache → fetches only missing pages → loads
detail cache → fetches only missing actors. 重跑只补缺失部分。

## 4. Region classification / 中国区域分类

Deterministic mapping, no external service:

1. **Postal code prefix** (2 digits) → province
   (e.g. `51xxxx/52xxxx` → Guangdong, `25–27` → Shandong, `999077` → Hong Kong).
   邮编前两位 → 省份（主信号，覆盖率 ~100%）。
2. Fallbacks: English province keywords (`Zhejiang Province`), spaced pinyin
   (`SHAN DONG`), city dictionary (~250 prefecture-level cities).
   回退：英文省名关键词、带空格拼音、城市字典。
3. Foreign addresses (US states/country words, 5-digit ZIP) → `境外? Overseas`.
   境外地址（美国州名/国家词/5 位邮编）→「境外?」。
4. Anything else → `未知? Unknown` with the best available hint kept in the
   City column. 其余标「未知?」，城市列保留可推断信息。

Regions follow the national standard division: 华北/东北/华东/华中/华南/西南/西北
(+ Overseas/Unknown). Output is sorted region → province → SRN and a
`Summary 统计` sheet aggregates actor & person counts per region.

## 5. Packaging / 打包

`gui.py` is frozen with PyInstaller (`--onefile --windowed`) by
`.github/workflows/build.yml` on 5 runners:
`windows-latest` (x64), `windows-11-arm` (ARM64), `macos-15-intel` (x64),
`macos-14` (ARM64), `ubuntu-latest` (x64). Artifacts are attached to the
GitHub Release created for each `v*` tag.
GitHub Actions 在 5 种运行器上用 PyInstaller 构建单文件可执行程序，
打 `v*` 标签时自动发布到 Release。

Tkinter ships with CPython on Windows/macOS; Linux builds link the runner's
`python3-tk`. 跨平台 GUI 依赖标准库 Tkinter，无额外 GUI 依赖。

## 6. Project layout / 目录结构

```
eudamed/            library 库
  client.py         sessions, retries, backoff 会话/重试/退避
  api.py            endpoints + payload extractors 接口与字段提取
  crawler.py        orchestration, checkpoints, stop/progress hooks 编排/断点/回调
  classify.py       postal/city → province → region 区域分类
  export.py         Excel/CSV writers, splitting, summary sheet 导出
gui.py              Tkinter GUI 图形界面
cli.py              command line 命令行
tools/              screenshot helper 截图工具
tests/              unit tests 单元测试
docs/               usage & technical docs 文档
.github/workflows/  release builds 自动构建
```
