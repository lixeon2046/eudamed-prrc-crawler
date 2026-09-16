# EUDAMED PRRC 抓取工具（合规负责人信息批量采集）

[English README](README.md)

跨平台工具（图形界面 GUI + 命令行 CLI），抓取 **欧盟医疗器械数据库 EUDAMED**
（`ec.europa.eu/tools/eudamed`，公开数据、无需登录）中全部注册经济运营商
（如：全部中国制造商）的 **合规负责人 Person Responsible for Regulatory
Compliance (PRRC)** 信息：姓名、电话、邮箱；可选公司信息与中国区域分类；
最终汇总为 **一个 Excel / CSV 文件**。

> 仅使用 EUDAMED 公开接口，无需账号与密钥。
> 请合理设置并发（默认 12），勿对欧盟服务器造成压力。

![GUI](screenshots/gui_main.png)

## 功能特性

- **GUI（Tkinter）与 CLI 双入口**，同一引擎；支持
  **Windows 11（x64 / ARM64）、macOS（Intel / Apple Silicon）、Linux**
- 抓取范围可选：国家、主体类型（制造商 / 欧代 / 进口商 / 经销商 / …）、语言
- 抓取内容可选：PRRC 联系人、公司信息（邮箱/电话/网站/地址）、
  中国区域分类（华北/东北/华东/华中/华南/西南/西北，匹配不到自动标注"?"）
- 输出：**单个 Excel**（或 CSV），支持按行数分卷（`_part01…`）
- **断点续传**：进度保存在 `data/` 目录，随时停止、随时续抓，只补抓缺失部分
- 网络自适应：并发数 / 请求间隔 / 超时 / 重试次数均可调；429/5xx/断连自动退避重试
- 中国数据集自动附带"区域统计"表（各区域厂商数、联系人数）

## 快速开始（源码运行，无需打包）

需要 Python ≥ 3.9（Windows/macOS 自带 Tkinter；Debian/Ubuntu 执行
`sudo apt install python3-tk`）。

```bash
pip install -r requirements.txt

python gui.py          # 图形界面
python cli.py --help   # 命令行
```

### 图形界面

```bash
python gui.py
```

选择 国家 / 主体类型 / 抓取内容 / 输出文件，点击 **▶ Start Crawl 开始抓取**。
进度与日志实时显示；**■ Stop 停止** 会保存进度，下次点击开始即断点续传。

![GUI 运行中](screenshots/gui_running.png)

### 命令行示例

```bash
# 全部中国制造商 + PRRC，按区域分类输出 Excel
python cli.py --country CN --region --output EUDAMED_PRRC_CN_by_Region.xlsx

# 追加公司信息（邮箱/电话/网站/地址）
python cli.py --country CN --region --company --output out.xlsx

# 全部国家、欧代，CSV 每 1500 行分卷
python cli.py --country "" --actor-type refdata.actor-type.authorised-representative \
              --format csv --split 1500 --output out.csv

# 不联网，直接用缓存数据重建 Excel
python cli.py --skip-crawl --region --output out.xlsx
```

## 预编译可执行文件

GitHub Releases 提供单文件可执行程序：
`windows-x64`、`windows-arm64`、`macos-x64`、`macos-arm64`、`linux-x64`
（打 `v*` 标签时由 GitHub Actions 自动构建，见 `.github/workflows/build.yml`）。

## 输出格式

每个 PRRC 联系人一行，按 区域 → 省份 → SRN 排序，同一厂商的多位联系人连续排列：

| Region 区域 | Province 省份 | City 城市 | Actor ID / SRN | Name 厂商名称 | Person # | 合规负责人 | 电话 | 邮箱 |
|---|---|---|---|---|---|---|---|---|
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | 示例医疗公司 | 1 | 张三 | +86-574-… | prrc@example.com |
| 华东 East China | 浙江 Zhejiang | Ningbo | CN-MF-000000123 | 示例医疗公司 | 2 | 李四 | +86-574-… | qa@example.com |

未公示 PRRC 的厂商输出一行 `(no PRRC listed)`；第二个工作表 `Summary 统计`
汇总各区域厂商数与联系人数。

## 文档

- [使用说明（中文）](docs/USAGE_zh.md) · [Usage guide (EN)](docs/USAGE.md)
- [技术说明（接口逆向、断点续传、限流策略）](docs/TECHNICAL.md)
- [发布/上传指南](docs/PUBLISHING.md)

## 合规与礼仪

EUDAMED 公开数据由欧盟委员会为监管透明度目的发布。本工具只读取公开页面/接口，
使用自定义 User-Agent 自标识，对服务器错误采用指数退避重试，结果仅保存在本地。
使用者需自行遵守来源网站使用条款及适用数据保护法规（所抓取的为监管透明度目的
而公开的企业业务联系信息）。

## 许可证

MIT — 见 [LICENSE](LICENSE)。
