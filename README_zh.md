# EUDAMED PRRC Crawler

[English README.md](README.md) · [更新日志](CHANGELOG.md)

一个跨平台的 GUI + CLI 工具：读取欧盟医疗器械数据库 **EUDAMED** 的公开数据，
批量提取每家经济运营商（如全部中国制造商）的 **合规负责人（PRRC）** 联系方式
——姓名、电话、邮箱——并可附带公司信息与中国区域分类，导出为单个 Excel/CSV。

> **v1.1（2026-12）可靠性版本**：原子化断点、索引自动刷新、429 熔断保护。
> 遇到限流会“保存进度后停止”，而不是在 20–40 分钟的封禁窗口里干等。
> 详见[更新内容](#v11-更新内容)。

> **数据源说明**：EUDAMED 前端接口已对机器访问限流；2026 年 12 月的 429 响应
> 明确要求自动化客户端改用[官方 Public API](https://developer.datalake.sante.service.ec.europa.eu/api-details#api=94b9e658-d721-4b58-8d96-022c490f7a17)。
> v1.1 仍使用前端接口，但默认 6 并发、遇 429 自动停止、进度可恢复。
> 规划中的 v2.0 会把 actor 索引迁到官方 API（官方只有 PRRC 姓名、没有联系方式，
> 因此联系人增强仍将是可选流程）。

![GUI](screenshots/gui_main.png)

## 功能

- **GUI（Tkinter）+ CLI**，同一引擎；支持 Windows 10/11（x64/ARM64）、
  macOS（Intel/Apple Silicon）、Linux，Python ≥ 3.9。
- **范围筛选**：国家、主体类型（制造商/欧代/进口商/经销商…）、响应语言。
- **抓取内容**：PRRC 联系方式、公司信息（邮箱/电话/网站/地址）、
  中国区域分类（华北/东北/华东/华中/华南/西南/西北）。
- **单个工作簿**：一行一位 PRRC；可按行数分卷；`Summary 统计` sheet
  汇总各区域厂商数与联系人数。
- **断点续传、崩溃安全**：页面级 + actor 级断点；索引与错误文件原子写入；
  中断不会留下“看似完整、实际残缺”的索引。
- **索引自动刷新**：缓存索引 6 小时后自动重新校验（`--refresh-hours`），
  新注册厂商不会永远漏掉。
- **限流保护**：429 时保存进度并停止，给出明确提示；立即重试只会延长封禁。
- **多语言缓存隔离**：`--lang de` 使用独立缓存，不会和英文数据混在一起。

## 快速开始（源码运行）

需要 Python ≥ 3.9 且带 Tkinter（Windows/macOS 自带；Debian/Ubuntu 执行
`sudo apt install python3-tk`）。

```bash
pip install -r requirements.txt
python gui.py          # 图形界面
python cli.py --help   # 命令行
```

### GUI

选择国家 / 主体类型 / 抓取内容 / 输出文件，点击 **▶ Start Crawl 开始抓取**。
进度与日志实时显示；**■ Stop** 会保存进度，下次运行自动续传；
**Rebuild Excel** 不联网，直接用本地缓存重建导出。

### CLI 示例

```bash
# 中国制造商 + PRRC，按区域分类导出 Excel
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx

# 同时抓公司邮箱/电话/网站/地址
python cli.py --country CN --region --company --output out.xlsx

# 全部国家、欧代，CSV 每 1500 行分卷
python cli.py --country "" --actor-type refdata.actor-type.authorised-representative \
              --format csv --split 1500 --output out.csv

# 强制刷新索引（忽略 6 小时缓存）
python cli.py --country CN --refresh-hours 0 --output out.xlsx

# 不联网，用缓存重建 Excel
python cli.py --skip-crawl --region --output out.xlsx
```

## 输出格式

一行一位 PRRC，按 actor 分组（开启区域分类时按 区域 → 省份 → SRN 排序）：

| Region 区域 | Province 省份 | City 城市 | Actor ID / SRN | Name 厂商名称 | Person # | PRRC name | Telephone | Email |
|---|---|---|---|---|---|---|---|---|
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 1 | San Zhang | +86-574-… | prrc@example.com |
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | Example Medical Co. | 2 | Si Li | +86-574-… | qa@example.com |

未公示 PRRC 的厂商输出一行 `(no PRRC listed)`；未抓取详情的厂商标记
`(not fetched)`。第二个 sheet `Summary 统计` 按区域汇总厂商数与联系人数。

## 工作原理

工具复现了 EUDAMED Angular 前端的两个公开接口：

| 用途 | 请求 |
|---|---|
| 厂商搜索 | `GET /tools/eudamed/api/eos?page=…&pageSize=…&languageIso2Code=en&actorTypeCode=…&countryIso2Code=…` |
| 厂商详情 | `GET /tools/eudamed/api/actors/{uuid}/publicInformation?languageIso2Code=en` |

搜索接口每页最多返回 **300 行**，但 `totalPages` 按请求的 pageSize 计算；
v1.1 会把 pageSize 钳制到 300，并用 `totalPages × 实际行数` 与
`totalElements` 做完整性校验。PRRC 的邮箱/电话只存在于详情接口，
官方 Public API 不提供，这是本项目仍然需要详情抓取的原因。

## 限流与合规使用

EUDAMED 对突发请求返回 `HTTP 429`，`Retry-After` 可能长达几十分钟，
而且在封禁期内继续请求会延长封禁。v1.1 因此：

- 默认 **6 个详情并发 / 4 个索引并发**，并加入随机抖动；
- `Retry-After` 超过 60 秒直接停止，不“睡”完整个窗口；
- **连续两次 429** 就中止本次抓取，保留断点；
- 不再把 429 交给 `urllib3` 重试（那会静默卡住整个 `Retry-After` 时长）。

中国全量约 7,800 次请求，建议分多次运行；重复执行同一命令会自动续传。
如果只需要 actor 全量（公司信息 + PRRC 姓名），官方 Public API 约 **9 次请求**
即可拉完，详见 [docs/TECHNICAL.md](docs/TECHNICAL.md)。

请保持合理并发，并遵守数据源使用条款与适用的个人信息保护法规。

## v1.1 更新内容

- **修复**：索引阶段中断仍写出半成品 `actors_index.json`，后续运行永久信任它。
- **修复**：索引永不刷新，新注册厂商永远抓不到。
- **修复**：`pageSize > 300` 静默丢数据。
- **修复**：苏州/福州/泰州/宜春等重名城市误判省份；外国邮编被当成中国邮编。
- **修复**：GUI 手输国家代码时静默回退 CN。
- **新增**：429 熔断、原子写断点、索引 meta 与 TTL、`--refresh-hours`、
  `--max-pages`、离线 `--skip-crawl`、SIGINT 处理与规范退出码。
- **新增**：33 个单元测试（`python -m unittest discover -s tests -t .`）。

完整列表见 [CHANGELOG.md](CHANGELOG.md)。

## 预编译版本

GitHub Releases 提供单文件可执行程序：`windows-x64`、`windows-arm64`、
`macos-x64`、`macos-arm64`、`linux-x64`，由 GitHub Actions 在 `v*` 标签时自动构建。

## 文档

- [使用说明（中文）](docs/USAGE_zh.md) · [Usage guide (EN)](docs/USAGE.md)
- [技术说明（接口、断点、限流）](docs/TECHNICAL.md)
- [发布指南](docs/PUBLISHING.md)
- [更新日志](CHANGELOG.md)

## 法律与使用边界

EUDAMED 公开数据由欧盟委员会为透明度目的发布。本工具只读取公开页面/接口，
使用自定义 User-Agent，遇到服务端错误会退避，结果只保存在本地。
使用者需自行遵守数据源使用条款及适用的个人信息保护法规。
PRRC 的姓名、邮箱、电话属于个人数据：仅用于合法的法规事务目的，
不要二次分发抓取结果，不再需要时请删除本地副本。

## 许可

MIT — 见 [LICENSE](LICENSE)。
