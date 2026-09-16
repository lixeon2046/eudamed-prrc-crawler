# 使用说明（中文）

## 1. 安装

### 方式 A — 预编译可执行文件（推荐普通用户）

从 **GitHub Releases** 下载对应平台压缩包并解压：

| 平台 | 文件 |
|---|---|
| Windows 11/10 x64 | `EUDAMED-PRRC-Crawler_windows-x64.zip` |
| Windows 11 ARM64 | `EUDAMED-PRRC-Crawler_windows-arm64.zip` |
| macOS Intel | `EUDAMED-PRRC-Crawler_macos-x64.zip` |
| macOS Apple Silicon | `EUDAMED-PRRC-Crawler_macos-arm64.zip` |
| Linux x64 | `EUDAMED-PRRC-Crawler_linux-x64.zip` |

运行 `EUDAMED-PRRC-Crawler`（Windows/macOS 双击；Linux 执行
`./EUDAMED-PRRC-Crawler`）。macOS 首次运行请 右键 → 打开（未签名公证）。

### 方式 B — 源码运行

```bash
git clone https://github.com/<你的账号>/eudamed-prrc-crawler.git
cd eudamed-prrc-crawler
python -m pip install -r requirements.txt
python gui.py         # 图形界面
# 或
python cli.py --help  # 命令行
```

Linux 缺少 Tkinter 时：`sudo apt install python3-tk`（Debian/Ubuntu）或
`sudo dnf install python3-tkinter`（Fedora）。

## 2. 图形界面操作

1. **Search Filters 搜索条件** — 选择 *Country 国家*（默认 `CN - China`；
   选 "(All countries)" 抓全球）与 *Actor Type 主体类型*
   （制造商 / 欧代 / 进口商 / 经销商 / …）。列表在网络可达时从 EUDAMED
   参考数据实时加载。
2. **Data to Extract 抓取内容** — 勾选所需：
   - *PRRC contacts 合规负责人*（必选）：每位合规负责人的 姓名 / 电话 / 邮箱；
   - *Company info 公司信息*：公司邮箱、电话、网站、注册地址、EORI/VAT/工商注册号；
   - *Region classification 区域分类*：增加 区域/省份/城市 列与统计工作表
     （仅对中国数据有意义，其他国家自动关闭）。
3. **Output 输出** — Excel（.xlsx）或 CSV；输出文件路径；可选
   *每 N 行分卷*（0 = 单一文件；如 1500 会生成 `out_part01.xlsx`、`out_part02.xlsx`…）。
4. **Network 网络** — 按你的网络条件调整：
   - *Workers 并发*：并行请求数（默认 12；EUDAMED 可承受约 12–20；
     重试多就调低，网速快可调高）；
   - *Delay/req 间隔*：每次请求前的礼貌停顿（0 = 不停）；
   - *Timeout 超时 / Retries 重试*：单请求超时秒数与重试次数。
5. 点击 **▶ Start Crawl 开始抓取**。进度条显示
   `阶段: 已完成/总数 (速率, 预计剩余)`，日志区实时滚动。
6. **■ Stop 停止** 优雅取消 — 已抓数据全部保留在 `data/`，
   下次点开始即**断点续传**，只补抓缺失部分。
7. **Rebuild Excel 用缓存重建** 不联网、直接用本地缓存重新导出
   （改格式/分卷/区域选项后可用它重新生成）。
8. **Open Folder 打开目录** 打开 `data/` 断点目录。

设置自动记忆在 `data/gui_settings.json`。

## 3. 命令行参数

```
python cli.py [选项]

--country CN            ISO2 国家代码；空字符串 = 全部国家
--actor-type CODE       如 refdata.actor-type.manufacturer（默认制造商）
--lang en               响应语言
--page-size 100         搜索分页大小（服务器上限 100）
--index-workers 6       搜索页并发
--workers 12            厂商详情并发
--delay 0.0             每请求前停顿秒数
--timeout 60            单请求超时（秒）
--attempts 6            单请求重试次数
--limit N               只抓前 N 家（测试用）
--company               同时抓取公司级字段
--region                增加中国 区域/省份/城市 列 + 统计工作表
--format xlsx|csv       输出格式
--split N               每 N 行分卷（0 = 单文件）
--output PATH           输出文件路径
--skip-crawl            不联网，用缓存重建输出
--data-dir DIR          断点目录（默认 ./data）
-q                      安静模式
```

成功返回码 0。断点文件在 `--data-dir`（默认 `./data`）：
`index_pages*.jsonl`、`actors_index*.json`、`actors_detail*.jsonl`。
删除即可强制全量重抓。

## 4. 典型用法

**一次性国家报告（Excel、按区域分类）：**

```bash
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx
```

**每周刷新：** 重复执行同一命令即可 — 索引会重新核对，只抓新增/变更厂商。

**网络慢或不稳：**

```bash
python cli.py --workers 6 --delay 0.5 --timeout 90 --attempts 8
```

**中途中断：** 重新执行相同命令，自动断点续传。

## 5. 常见问题

| 现象 | 处理 |
|---|---|
| 开头大量 `HTTP 500/502` | EUDAMED 对突发并发限流；调低 Workers 并加 `--delay` |
| Linux 下 GUI 空白 | `sudo apt install python3-tk` |
| Windows 控制台中文乱码 | 仅控制台码页问题，不影响 Excel（UTF-8 正确） |
| 想完全重抓 | 删除 `data/`（或换 `--data-dir`） |
| 杀毒软件报打包 exe | PyInstaller 单文件打包的常见误报；可改用源码运行或为 exe 签名 |
