#!/usr/bin/env python3
"""EUDAMED PRRC Crawler — cross-platform GUI (Tkinter).

Runs on Windows 11 (x64 / ARM64), macOS and Linux with any Python >= 3.9
that includes Tkinter (bundled by default on Windows/macOS; on Debian/Ubuntu
install with: sudo apt install python3-tk).
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "EUDAMED PRRC Crawler 欧盟医疗器械数据库 · 合规负责人抓取工具"

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

DATA_DIR = os.path.join(APP_DIR, "data")
SETTINGS_FILE = os.path.join(DATA_DIR, "gui_settings.json")

from eudamed import __version__, api  # noqa: E402
from eudamed.client import configure, rate_limit_status  # noqa: E402
from eudamed.crawler import CrawlOptions, EudamedCrawler  # noqa: E402
from eudamed.export import export  # noqa: E402

FALLBACK_ACTOR_TYPES = [
    ("refdata.actor-type.manufacturer", "Manufacturer 制造商"),
    ("refdata.actor-type.authorised-representative", "Authorised Representative 欧代"),
    ("refdata.actor-type.importer", "Importer 进口商"),
    ("refdata.actor-type.distributor", "Distributor 经销商"),
    ("refdata.actor-type.system-producer", "System/Procedure Pack Producer 系统包生产者"),
]

COMMON_COUNTRIES = [
    ("CN", "China 中国"), ("", "(All countries 全部国家)"),
    ("US", "United States 美国"), ("DE", "Germany 德国"), ("GB", "United Kingdom 英国"),
    ("JP", "Japan 日本"), ("KR", "Korea 韩国"), ("FR", "France 法国"),
    ("IT", "Italy 意大利"), ("ES", "Spain 西班牙"), ("NL", "Netherlands 荷兰"),
    ("CH", "Switzerland 瑞士"), ("IN", "India 印度"), ("SG", "Singapore 新加坡"),
]


def open_path(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1120x840")
        self.minsize(960, 720)
        self.msg_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.crawler = None

        self._build_style()
        self._build_widgets()
        self._load_settings()
        self.after(120, self._poll_queue)
        self._load_reference_data_async()

    # ---------- UI construction ----------
    def _build_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 13, "bold"))
        style.configure("TLabelfield.Label", font=("Segoe UI", 10, "bold"))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))

    def _build_widgets(self):
        pad = {"padx": 8, "pady": 4}
        root = ttk.Frame(self)
        root.pack(fill="both", expand=True, padx=10, pady=8)

        ttk.Label(root, text=APP_TITLE, style="Title.TLabel").pack(anchor="w", pady=(0, 6))

        # --- search filters ---
        f_search = ttk.LabelFrame(root, text=" Search Filters 搜索条件 ")
        f_search.pack(fill="x", **pad)
        ttk.Label(f_search, text="Country 国家:").grid(row=0, column=0, sticky="e", padx=6, pady=6)
        self.country_var = tk.StringVar(value="CN")
        self.country_combo = ttk.Combobox(f_search, textvariable=self.country_var, width=22)
        self.country_combo.grid(row=0, column=1, sticky="w", pady=6)
        ttk.Label(f_search, text="Actor Type 主体类型:").grid(row=0, column=2, sticky="e", padx=6)
        self.actor_var = tk.StringVar()
        self.actor_combo = ttk.Combobox(f_search, textvariable=self.actor_var, width=28)
        self.actor_combo.grid(row=0, column=3, sticky="w")
        self._set_combo_values(self.actor_combo, FALLBACK_ACTOR_TYPES)
        self.actor_combo.current(0)

        # --- data options ---
        f_data = ttk.LabelFrame(root, text=" Data to Extract 抓取内容 ")
        f_data.pack(fill="x", **pad)
        self.opt_prrc = tk.BooleanVar(value=True)
        self.opt_company = tk.BooleanVar(value=False)
        self.opt_region = tk.BooleanVar(value=True)
        ttk.Checkbutton(f_data, variable=self.opt_prrc, state="disabled",
                        text="PRRC contacts 合规负责人 (姓名 Name / 电话 Phone / 邮箱 Email)").grid(
            row=0, column=0, sticky="w", padx=8, pady=3)
        ttk.Checkbutton(f_data, variable=self.opt_company,
                        text="Company info 公司信息 (邮箱/电话/网站/地址 Email/Phone/Website/Address)").grid(
            row=1, column=0, sticky="w", padx=8, pady=3)
        ttk.Checkbutton(f_data, variable=self.opt_region,
                        text="Region classification 区域分类 (华北/华东/华南… 仅中国 CN only)").grid(
            row=2, column=0, sticky="w", padx=8, pady=3)

        # --- output ---
        f_out = ttk.LabelFrame(root, text=" Output 输出 ")
        f_out.pack(fill="x", **pad)
        ttk.Label(f_out, text="Format 格式:").grid(row=0, column=0, sticky="e", padx=6, pady=5)
        self.fmt_var = tk.StringVar(value="xlsx")
        ttk.Radiobutton(f_out, text="Excel (.xlsx)", variable=self.fmt_var,
                        value="xlsx").grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(f_out, text="CSV (.csv)", variable=self.fmt_var,
                        value="csv").grid(row=0, column=2, sticky="w")
        ttk.Label(f_out, text="Split every N rows 每N行分卷:").grid(row=0, column=3, sticky="e", padx=6)
        self.split_var = tk.StringVar(value="0")
        ttk.Spinbox(f_out, from_=0, to=1000000, increment=500, width=8,
                    textvariable=self.split_var).grid(row=0, column=4, sticky="w")
        ttk.Label(f_out, text="File 文件:").grid(row=1, column=0, sticky="e", padx=6, pady=5)
        self.out_var = tk.StringVar(value=os.path.join(APP_DIR, "EUDAMED_PRRC_CN.xlsx"))
        ttk.Entry(f_out, textvariable=self.out_var, width=52).grid(
            row=1, column=1, columnspan=3, sticky="we", pady=5)
        ttk.Button(f_out, text="Browse 浏览", width=12,
                   command=self._browse_out).grid(row=1, column=4, sticky="w", padx=4)
        f_out.columnconfigure(1, weight=1)

        # --- network ---
        f_net = ttk.LabelFrame(root, text=" Network 网络 (adapt to your connection 根据你的网络条件调整) ")
        f_net.pack(fill="x", **pad)
        ttk.Label(f_net, text="Workers 并发:").grid(row=0, column=0, sticky="e", padx=6, pady=5)
        self.workers_var = tk.StringVar(value="6")
        ttk.Spinbox(f_net, from_=1, to=48, width=5, textvariable=self.workers_var).grid(
            row=0, column=1, sticky="w")
        ttk.Label(f_net, text="Delay/req 间隔(s):").grid(row=0, column=2, sticky="e", padx=6)
        self.delay_var = tk.StringVar(value="0")
        ttk.Spinbox(f_net, from_=0, to=10, increment=0.5, width=5,
                    textvariable=self.delay_var).grid(row=0, column=3, sticky="w")
        ttk.Label(f_net, text="Timeout 超时(s):").grid(row=0, column=4, sticky="e", padx=6)
        self.timeout_var = tk.StringVar(value="60")
        ttk.Spinbox(f_net, from_=10, to=300, width=5, textvariable=self.timeout_var).grid(
            row=0, column=5, sticky="w")
        ttk.Label(f_net, text="Retries 重试:").grid(row=0, column=6, sticky="e", padx=6)
        self.attempts_var = tk.StringVar(value="5")
        ttk.Spinbox(f_net, from_=1, to=20, width=5, textvariable=self.attempts_var).grid(
            row=0, column=7, sticky="w")
        tip = ttk.Label(f_net, foreground="#666", wraplength=900, justify="left",
                        text="Tip 提示: 502/timeout errors are retried automatically. A 429 stops "
                             "the run and keeps progress — wait a few minutes before resuming. "
                             "The index auto-refreshes every 6h; resume is built-in (data/).\n"
                             "502/超时自动重试；429 会安全停止并保留进度，请等待几分钟再继续；"
                             "索引每 6 小时自动刷新；断点续传已内置。")
        tip.grid(row=1, column=0, columnspan=8, sticky="w", padx=8, pady=(0, 4))

        # --- controls ---
        f_ctl = ttk.Frame(root)
        f_ctl.pack(fill="x", **pad)
        self.btn_start = ttk.Button(f_ctl, text="▶ Start Crawl 开始抓取", style="Accent.TButton",
                                    command=self._start)
        self.btn_start.pack(side="left", padx=4)
        self.btn_stop = ttk.Button(f_ctl, text="■ Stop 停止", command=self._stop, state="disabled")
        self.btn_stop.pack(side="left", padx=4)
        self.btn_rebuild = ttk.Button(f_ctl, text="Rebuild Excel 用缓存重建",
                                      command=self._rebuild)
        self.btn_rebuild.pack(side="left", padx=4)
        self.btn_open = ttk.Button(f_ctl, text="Open Folder 打开目录", command=lambda: open_path(DATA_DIR))
        self.btn_open.pack(side="left", padx=4)
        self.btn_about = ttk.Button(f_ctl, text="About 关于", command=self._about)
        self.btn_about.pack(side="right", padx=4)

        # --- progress ---
        f_prog = ttk.Frame(root)
        f_prog.pack(fill="x", **pad)
        self.progress = ttk.Progressbar(f_prog, mode="determinate", maximum=100)
        self.progress.pack(fill="x", side="top")
        self.status_var = tk.StringVar(value="Ready 就绪")
        ttk.Label(f_prog, textvariable=self.status_var, foreground="#333").pack(
            anchor="w", pady=(3, 0))

        # --- log ---
        f_log = ttk.LabelFrame(root, text=" Log 日志 ")
        f_log.pack(fill="both", expand=True, **pad)
        self.log_box = tk.Text(f_log, height=12, width=110, wrap="word", state="disabled",
                               font=("Consolas", 9), background="#111", foreground="#9f9")
        self.log_box.pack(fill="both", expand=True, padx=4, pady=4)

        self.update_idletasks()
        w = min(max(self.winfo_reqwidth() + 30, 1000), 1500)
        h = min(max(self.winfo_reqheight() + 20, 760), 1000)
        self.geometry("{}x{}".format(w, h))

    # ---------- helpers ----------
    @staticmethod
    def _set_combo_values(combo, pairs):
        combo._pairs = pairs  # type: ignore[attr-defined]
        combo["values"] = [label for _, label in pairs]

    @staticmethod
    def _combo_code(combo, default=None):
        pairs = getattr(combo, "_pairs", [])
        try:
            text = combo.get().strip()
        except Exception:  # noqa: BLE001
            text = ""
        if text:
            for code, label in pairs:
                if text == code or text == label:
                    return code
            if " - " in text:
                head = text.split(" - ", 1)[0].strip()
                for code, _ in pairs:
                    if head == code:
                        return code
        try:
            idx = combo.current()
        except Exception:  # noqa: BLE001
            idx = -1
        if 0 <= idx < len(pairs):
            return pairs[idx][0]
        return default

    def _resolve_country(self):
        text = self.country_var.get().strip()
        code = self._combo_code(self.country_combo, None)
        if code is not None:
            return code
        if not text or text.lower().startswith("(all"):
            return ""
        if re.match(r"^[A-Za-z]{2}$", text):
            return text.upper()
        raise ValueError(
            "Unknown country 未知国家: {!r}\n"
            "Pick a value from the list or type a two-letter ISO code (e.g. CN, DE)."
            .format(text))

    def _resolve_actor_type(self):
        text = self.actor_var.get().strip()
        code = self._combo_code(self.actor_combo, None)
        if code is not None:
            return code
        if text.startswith("refdata.actor-type."):
            return text
        raise ValueError("Unknown actor type 未知主体类型: {!r}".format(text))

    def _browse_out(self):
        fmt = self.fmt_var.get()
        types = [("Excel", "*.xlsx")] if fmt == "xlsx" else [("CSV", "*.csv")]
        p = filedialog.asksaveasfilename(defaultextension=".xlsx" if fmt == "xlsx" else ".csv",
                                         filetypes=types, initialfile=os.path.basename(self.out_var.get()))
        if p:
            self.out_var.set(p)

    def log(self, text):
        self.msg_queue.put(("log", text))

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.msg_queue.get_nowait()
                if kind == "log":
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", "[{}] {}\n".format(time.strftime("%H:%M:%S"), payload))
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
                elif kind == "progress":
                    done, total, text = payload
                    if total:
                        self.progress["maximum"] = total
                        self.progress["value"] = done
                    self.status_var.set(text)
                elif kind == "done":
                    self._on_finished(payload)
                elif kind == "countries":
                    self._set_combo_values(self.country_combo, payload)
                    code = self.country_var.get()
                    for i, (c, _) in enumerate(payload):
                        if c == code:
                            self.country_combo.current(i)
                            break
                elif kind == "actor_types":
                    self._set_combo_values(self.actor_combo, payload)
                    idx = next((i for i, (c, _) in enumerate(payload)
                                if c == api.DEFAULT_ACTOR_TYPE), 0)
                    self.actor_combo.current(idx)
        except queue.Empty:
            pass
        self.after(120, self._poll_queue)

    def _load_reference_data_async(self):
        def work():
            countries = api.reference_countries()
            if countries:
                pairs = [(iso, "{} - {}".format(iso, name)) for iso, name in countries]
                pairs.insert(0, ("", "(All countries 全部国家)"))
                self.msg_queue.put(("countries", pairs))
            types = api.reference_actor_types()
            if types:
                self.msg_queue.put(("actor_types", [(c, l) for c, l in types]))
        threading.Thread(target=work, daemon=True).start()

    # ---------- settings ----------
    def _load_settings(self):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                s = json.load(f)
            self.country_var.set(s.get("country", "CN"))
            self.fmt_var.set(s.get("format", "xlsx"))
            self.out_var.set(s.get("output", self.out_var.get()))
            workers = int(s.get("workers", 6))
            if int(s.get("settings_version", 1)) < 2 and workers > 6:
                # v1.0 defaulted to 12 workers; v1.1 lowers it to 6 because
                # EUDAMED now rate-limits bursts aggressively.
                workers = 6
            self.workers_var.set(str(workers))
            self.delay_var.set(str(s.get("delay", 0)))
            self.timeout_var.set(str(s.get("timeout", 60)))
            self.attempts_var.set(str(s.get("attempts", 5)))
            self.split_var.set(str(s.get("split", 0)))
            self.opt_company.set(bool(s.get("company", False)))
            self.opt_region.set(bool(s.get("region", True)))
        except Exception:
            pass
        code = self.country_var.get()
        pairs = COMMON_COUNTRIES
        self._set_combo_values(self.country_combo, pairs)
        for i, (c, _) in enumerate(pairs):
            if c == code:
                self.country_combo.current(i)
                break
        else:
            self.country_combo.current(0)

    def _save_settings(self):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "settings_version": 2,
                    "country": self._combo_code(self.country_combo, "CN"),
                    "format": self.fmt_var.get(),
                    "output": self.out_var.get(),
                    "workers": int(self.workers_var.get()),
                    "delay": float(self.delay_var.get()),
                    "timeout": int(self.timeout_var.get()),
                    "attempts": int(self.attempts_var.get()),
                    "split": int(self.split_var.get()),
                    "company": self.opt_company.get(),
                    "region": self.opt_region.get(),
                }, f, indent=1)
        except Exception:
            pass

    # ---------- actions ----------
    def _collect_options(self):
        country = self._resolve_country()
        actor_type = self._resolve_actor_type()
        configure(timeout=int(self.timeout_var.get()),
                  attempts=int(self.attempts_var.get()),
                  delay=float(self.delay_var.get()))
        option = CrawlOptions(
            data_dir=DATA_DIR,
            actor_type=actor_type,
            country=country or None,
            detail_workers=max(1, int(self.workers_var.get())),
            index_workers=max(1, min(8, int(self.workers_var.get()) // 2)),
            fetch_company=self.opt_company.get(),
            fetch_prrc=True,
            classify_region=self.opt_region.get(),
        )
        return option

    def _set_running(self, running, stoppable=True):
        state = "disabled" if running else "normal"
        self.btn_start.configure(state=state)
        self.btn_rebuild.configure(state=state)
        self.btn_stop.configure(state="normal" if running and stoppable else "disabled")

    def _start(self):
        if self.worker and self.worker.is_alive():
            return
        remaining, _ = rate_limit_status()
        if remaining > 60:
            messagebox.showwarning(
                "Rate limited 被限流",
                "EUDAMED asked to wait about {:.0f} more seconds.\n"
                "Starting now would only extend the block.\n\n"
                "EUDAMED 要求再等待约 {:.0f} 秒；现在重试只会延长封禁。"
                .format(remaining, remaining))
            return
        self._save_settings()
        try:
            option = self._collect_options()
            split = int(self.split_var.get() or 0)
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid settings 设置无效", str(exc))
            return
        self.stop_event.clear()
        reset_rate_limit()

        fmt = self.fmt_var.get()
        out = self.out_var.get()
        if not out.lower().endswith((".xlsx", ".csv")):
            out += ".xlsx" if fmt == "xlsx" else ".csv"

        with_region = self.opt_region.get()
        if with_region and option.country != "CN":
            with_region = False
            self.log("Region classification is China-only 区域分类仅适用于中国，已自动关闭。")
        with_company = self.opt_company.get()

        def progress_cb(**kw):
            message = kw.get("message")
            if message:
                self.log("[{}] {}".format(kw.get("phase", ""), message))
            done, total = kw.get("done"), kw.get("total")
            if done is not None and total:
                extra = ""
                if kw.get("rate"):
                    extra = "  ({:.1f}/s".format(kw["rate"])
                    if kw.get("eta"):
                        extra += ", eta {:.0f}s".format(kw["eta"])
                    extra += ")"
                self.msg_queue.put(("progress", (done, total,
                                                 "{}: {}/{}{}".format(
                                                     kw.get("phase", ""), done, total, extra))))

        self.crawler = EudamedCrawler(option, stop_event=self.stop_event,
                                      progress=progress_cb)

        def work():
            try:
                result = self.crawler.run()
                if result.rate_limited:
                    self.msg_queue.put(("done", ("rate_limited", result.error)))
                    return
                if result.stopped:
                    self.msg_queue.put(("done", ("stopped", 0)))
                    return
                if result.error and not result.actors:
                    self.msg_queue.put(("done", ("error", result.error)))
                    return
                paths = export(result.records, result.actors, out, fmt=fmt,
                               with_region=with_region, with_company=with_company,
                               split_rows=split)
                self.msg_queue.put(("done", ("ok", paths)))
            except Exception as exc:  # noqa: BLE001
                self.msg_queue.put(("done", ("error", repr(exc))))

        self._set_running(True)
        self.progress["value"] = 0
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.log("Crawl started 开始抓取: country={}, actorType={}, workers={}".format(
            option.country or "ALL", option.actor_type, option.detail_workers))

    def _stop(self):
        self.stop_event.set()
        self.log("Stop requested — finishing current requests… 正在停止…")
        self.btn_stop.configure(state="disabled")

    def _on_finished(self, payload):
        kind, data = payload
        self._set_running(False)
        if kind == "ok":
            self.status_var.set("Done 完成")
            self.progress["value"] = self.progress["maximum"]
            for path in data:
                self.log("Wrote 已输出: {}".format(path))
            messagebox.showinfo("Done 完成",
                                "Export written 已导出:\n" + "\n".join(data))
        elif kind == "stopped":
            self.status_var.set("Stopped 已停止 (progress saved 进度已保存)")
            self.log("Stopped. Progress is checkpointed — press Start to resume "
                     "已停止，再次点击开始可断点续传。")
        elif kind == "rate_limited":
            self.status_var.set("Rate limited 被限流")
            self.log("RATE LIMITED: {}".format(data))
            self.log("Progress is saved. Wait a few minutes, then press Start to resume "
                     "— retrying immediately only extends the block. "
                     "进度已保存，请等待几分钟后再点开始；立即重试会延长封禁。")
            messagebox.showwarning(
                "Rate limited 被限流",
                "EUDAMED temporarily refused requests (HTTP 429).\n\n"
                "Progress is saved. Wait a few minutes before retrying; retrying "
                "immediately makes the block longer.\n\n"
                "EUDAMED 暂时拒绝请求（429）。进度已保存，请等待几分钟后再试；"
                "立即重试会延长封禁时间。")
        else:
            self.status_var.set("Error 错误")
            self.log("ERROR: {}".format(data))
            messagebox.showerror("Error 错误", str(data))

    def _rebuild(self):
        if self.worker and self.worker.is_alive():
            return
        self._save_settings()
        try:
            option = self._collect_options()
            split = int(self.split_var.get() or 0)
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid settings 设置无效", str(exc))
            return
        fmt = self.fmt_var.get()
        out = self.out_var.get()
        if not out.lower().endswith((".xlsx", ".csv")):
            out += ".xlsx" if fmt == "xlsx" else ".csv"
        with_region = self.opt_region.get() and option.country == "CN"
        if self.opt_region.get() and not with_region:
            self.log("Region classification is China-only 区域分类仅适用于中国，已自动关闭。")
        with_company = self.opt_company.get()

        def work():
            try:
                crawler = EudamedCrawler(option)
                actors = crawler.fetch_index(offline=True)
                records = crawler.load_done()
                paths = export(records, actors, out, fmt=fmt,
                               with_region=with_region,
                               with_company=with_company,
                               split_rows=split)
                self.msg_queue.put(("done", ("ok", paths)))
            except Exception as exc:  # noqa: BLE001
                self.msg_queue.put(("done", ("error", repr(exc))))

        self._set_running(True, stoppable=False)
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.log("Rebuilding export from cached data… 正在用缓存数据重建导出…")

    def _about(self):
        messagebox.showinfo(
            "About 关于",
            APP_TITLE + "\n\n"
            "Version 版本: {}\n"
            "Data source 数据源: EUDAMED public search (ec.europa.eu)\n"
            "Fields 字段: Actor SRN / Name / PRRC (name, phone, email)\n\n"
            "v1.1: atomic checkpoints, index auto-refresh (6h), 429 cooldown.\n"
            "v1.1：原子化断点、索引 6 小时自动刷新、429 冷却保护。\n\n"
            "Uses only the public, no-login EUDAMED API. Please crawl responsibly:\n"
            "仅使用 EUDAMED 公开接口，请合理设置并发，勿对服务器造成压力。\n\n"
            "License 许可: MIT".format(__version__))


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
