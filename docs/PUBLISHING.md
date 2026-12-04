# Publishing Guide / 发布上传指南

How to publish this project to GitHub so the whole world can use it.
如何将本项目发布到 GitHub，供全球用户使用。

## 0. Prerequisites 前置条件

- A GitHub account 一个 GitHub 账号: https://github.com/signup
- Git installed 已安装 Git: https://git-scm.com/downloads
  (`git --version` to check 检查)
- (Optional 可选) GitHub CLI `gh` for browser-based auth:
  https://cli.github.com/

## 1. Create the repository on GitHub 在 GitHub 建仓库

1. Sign in → click **+** (top right) → **New repository** 新建仓库.
2. Repository name 仓库名: `eudamed-prrc-crawler`
3. Description 描述 (copy/paste 可直接粘贴):
   `Cross-platform GUI+CLI crawler for EUDAMED public data: batch-extract Person Responsible for Regulatory Compliance (PRRC) contacts of medical-device economic operators. 跨平台图形界面+命令行工具，批量抓取 EUDAMED 公开数据中医疗器械经济运营商的合规负责人(PRPC/PRRC)联系信息。`
4. **Public** (so everyone can use it 全球可见).
5. Do **NOT** tick "Add a README" (this project already has one
   不要勾选初始化 README，本仓库已自带).
6. Click **Create repository** 创建.

GitHub then shows the empty-repository quick-setup commands — you will use
the "push an existing repository" variant below 之后使用下面的推送命令.

## 2. Configure git identity (first time only) 配置 git 身份（仅首次）

```bash
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"
```

## 3. Commit & push 提交并推送

From the project folder 在项目目录执行:

```bash
git add -A
git commit -m "feat: EUDAMED PRRC crawler (GUI+CLI, resumable, region classification)"
git branch -M main
git remote add origin https://github.com/<your-account>/eudamed-prrc-crawler.git
git push -u origin main
```

If `git push` asks for credentials 若推送要求凭据: use a
**Personal Access Token** 使用个人访问令牌
(GitHub → Settings → Developer settings → Personal access tokens →
tokens (classic) → Generate, scope: `repo`) as the password, or use
`gh auth login` once and push again 或登录一次 gh 后再推送.

## 4. Publish the first release + binaries 发布首个版本与安装包

Binaries are built automatically by GitHub Actions 可执行文件由 Actions 自动构建.

```bash
git tag v1.1.0
git push origin v1.1.0
```

Then on GitHub 然后在 GitHub 页面:
**Actions** tab → the "Build release binaries" run finishes (~5 min) →
**Releases** → `v1.1.0` now contains the 5 platform zips as release assets.
Actions 页签等待构建完成（约 5 分钟）→ Releases 页的 v1.1.0 即附带 5 个平台压缩包。

## 5. Make it discoverable 让别人更容易找到

- Settings → Pages (optional 可选): not needed, README renders on the repo home.
- Add topics 添加主题标签 (repo → gear icon next to *About*):
  `eudamed` `mdr` `ivdr` `medical-devices` `prrc` `crawler` `scraper`
  `regulatory-affairs` `gui` `tkinter` `excel`
- Pin the repo on your profile 置顶到个人主页.

## 6. Ongoing maintenance 后续维护

- New release 新版本: bump `eudamed/__init__.py` `__version__`, commit,
  `git tag v1.1.0 && git push origin v1.1.0` → new binaries auto-published.
- Data refreshes are **not** committed (checkpoints & xlsx are git-ignored);
  users crawl on their own machines 数据不入库，用户各自抓取.

## 7. Legal note 法务提示

The scraped dataset is public regulatory-transparency data published by the
European Commission; the tool itself is MIT-licensed. State this in the repo
(README already does) and keep the "crawl responsibly" notice.
所抓数据为欧盟委员会公开的监管透明度数据；工具本身 MIT 许可。README 已含
合规与礼仪声明，请保留。
