# 使用说明（中文）

## 1. 安装

### 方式 A —— 预编译程序（推荐给最终用户）

从 **GitHub Releases** 下载对应平台的压缩包并解压：

| 平台 | 文件 |
|---|---|
| Windows 11/10 x64 | `EUDAMED-PRRC-Crawler_windows-x64.zip` |
| Windows 11 ARM64 | `EUDAMED-PRRC-Crawler_windows-arm64.zip` |
| macOS Intel | `EUDAMED-PRRC-Crawler_macos-x64.zip` |
| macOS Apple Silicon | `EUDAMED-PRRC-Crawler_macos-arm64.zip` |
| Linux x64 | `EUDAMED-PRRC-Crawler_linux-x64.zip` |

运行 `EUDAMED-PRRC-Crawler`（Windows/macOS 双击，Linux 执行
`./EUDAMED-PRRC-Crawler`）。macOS 首次打开需右键 → 打开（程序未公证）。

### 方式 B —— 源码运行

```bash
git clone https://github.com/<your-account>/eudamed-prrc-crawler.git
cd eudamed-prrc-crawler
python -m pip install -r requirements.txt
python gui.py        # 图形界面
# 或
python cli.py --help # 命令行
```

Linux 缺少 Tkinter：`sudo apt install python3-tk`（Debian/Ubuntu）或
`sudo dnf install python3-tkinter`（Fedora）。

## 2. GUI 操作

1. **搜索条件** —— 选择*国家*（默认 `CN - China`；选“(All countries)”抓全球）
   和*主体类型*。列表在联网时从 EUDAMED 实时加载；也可以直接输入两位国家码
   （如 `PL`）或 `refdata.actor-type.*` 代码。无法识别的值会报错，
   不再静默回退成 CN。
2. **抓取内容**：
   - *PRRC 联系方式*（始终开启）：姓名 / 电话 / 邮箱。
   - *公司信息*：公司邮箱、电话、网站、地址。
   - *区域分类*：增加 区域/省份/城市 列和统计 sheet。**仅适用于中国**，
     选其他国家会自动关闭。
3. **输出** —— Excel 或 CSV；输出路径；可选“每 N 行分卷”（0 = 单文件；
   例如 1500 会生成 `out_part01.xlsx`…）。
4. **网络** —— 默认值刻意保守：
   - *并发*：6（索引并发为其一半）。只有在没有重试时才考虑调高；
     EUDAMED 会对突发请求限流。
   - *间隔*：每个请求前的礼貌等待。
   - *超时 / 重试*：针对 5xx/超时的单请求超时与尝试次数。
5. 点击 **▶ Start Crawl 开始抓取**，进度条显示 `阶段: 已完成/总数 (速率, ETA)`。
6. **■ Stop** 会优雅停止——已抓取内容保留在 `data/`，索引不会被标记为完整；
   下次 **Start** 自动续传。
7. **Rebuild Excel** 不联网，直接用本地缓存重建导出（抓取完成后改格式/分卷/
   区域，或遇到 429 后使用）。
8. **Open Folder** 打开 `data/` 断点目录。

设置保存在 `data/gui_settings.json`。

### 被 EUDAMED 限流（HTTP 429）时

GUI 会显示 **Rate limited 被限流**，保留断点，并提示等待几分钟。
不要反复点 Start：封禁期内的每次请求都会延长封禁（实测 83 秒 → 1,172 秒 →
2,321 秒）。等待后继续即可，已抓的页面和 actor 会复用。

## 3. CLI 参数

```
python cli.py [options]

--country CN            两位国家码；空字符串 = 全部国家
--actor-type CODE       如 refdata.actor-type.manufacturer（默认）
--lang en               响应语言（非 en 使用独立缓存）
--page-size 100         搜索每页行数，超过 300 会被钳制
--index-workers 4       索引页并发
--workers 6             详情并发
--delay 0.0             每个请求前等待秒数
--timeout 60            单请求超时（秒）
--attempts 5            5xx/超时的尝试次数
--refresh-hours 6       索引超过 N 小时自动重新校验（0 = 每次）
--limit N               只抓前 N 个 actor（测试）
--max-pages N           只抓前 N 个索引页（测试；不会缓存为完整索引）
--company               同时抓公司邮箱/电话/网站/地址
--region                增加中国区域/省份/城市列与统计 sheet
--format xlsx|csv       输出格式
--split N               每 N 行分卷（0 = 单文件）
--output PATH           输出路径
--skip-crawl            不联网，用缓存重建导出
--data-dir DIR          断点目录（默认 ./data）
-q, --quiet             只输出错误
--version               显示版本
```

**退出码**

| 退出码 | 含义 |
|---:|---|
| 0 | 成功 |
| 1 | 没有可导出的数据 |
| 2 | 完成但存在详情错误（或抓取失败） |
| 3 | 被限流 / 中止（进度已保存） |
| 130 | 用户中断（Ctrl+C） |

断点文件位于 `--data-dir`（默认 `./data`）：`index_pages*.jsonl`、
`actors_index*.json`、`index_meta*.json`、`actors_detail*.jsonl`。
删除它们可强制全量重抓。

## 4. 常见流程

**一次性国别报告（Excel + 区域分类）：**

```bash
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx
```

**刷新已有数据：** 重复执行同一命令。索引超过 6 小时会自动重新校验，
过期页会重取，只补缺失的 actor 详情。

**强制全量刷新：** `--refresh-hours 0`。

**快速测试，不抓完整索引：** `--max-pages 2 --limit 20`（部分索引不会缓存为完整）。

**离线重建：** `--skip-crawl`。

**网络慢/不稳定：** `--workers 4 --delay 0.5 --timeout 90`。

**中断或被限流：** 稍后重复执行同一命令，会从断点续传。

## 5. 故障排查

| 现象 | 处理 |
|---|---|
| 出现 `HTTP 429` / “Rate limited” | 等待几分钟后再执行同一命令；不要立即重试，会延长封禁。 |
| 大量 `HTTP 500/502` | 降低 `--workers`，加 `--delay`。 |
| Linux 下 GUI 空白 | `sudo apt install python3-tk`。 |
| Windows 控制台 `UnicodeEncodeError` | 不影响结果（控制台编码问题）；Excel/CSV 均为 UTF-8。 |
| 想彻底重抓 | 删除 `data/` 或换一个 `--data-dir`。 |
| 杀毒软件报毒 | PyInstaller 单文件常见误报；可改用源码运行或自行签名。 |
| `--skip-crawl` 提示无缓存索引 | 先不带 `--skip-crawl` 运行一次。 |
