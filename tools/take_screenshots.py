#!/usr/bin/env python3
"""Capture GUI screenshots for the repository (Windows).

Uses the Win32 PrintWindow API so the capture works even when the window is
covered by other applications.
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gui  # noqa: E402

SHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)

GA_ROOT = 2


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_ulong), ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_ushort),
        ("biBitCount", ctypes.c_ushort), ("biCompression", ctypes.c_ulong),
        ("biSizeImage", ctypes.c_ulong), ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_ulong),
        ("biClrImportant", ctypes.c_ulong),
    ]


def capture_window(hwnd):
    from PIL import Image
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    gdi32.SelectObject(mem_dc, bmp)
    user32.PrintWindow(hwnd, mem_dc, 2)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)
    return img


def capture(app, name):
    app.update_idletasks()
    app.update()
    hwnd = ctypes.windll.user32.GetAncestor(app.winfo_id(), GA_ROOT)
    img = capture_window(hwnd)
    path = os.path.join(SHOT_DIR, name)
    img.save(path)
    print("saved", path, img.size)


def main():
    app = gui.App()
    app.geometry("+40+20")
    app.out_var.set("EUDAMED_PRRC_CN.xlsx")

    def shoot_ready():
        capture(app, "gui_main.png")
        app.log("[index] Search reports totalElements=7715 totalPages=78")
        app.log("[index] Index complete: 7715 actors")
        app.log("[detail] Resuming: 0 already fetched; to fetch: 7715")
        app.log("[detail] progress 2900/7715 (3.4/s, eta 1263s)")
        app.progress["maximum"] = 7715
        app.progress["value"] = 2900
        app.status_var.set("detail: 2900/7715  (3.4/s, eta 1263s)")
        app.update_idletasks()
        app.update()
        time.sleep(0.4)
        capture(app, "gui_running.png")
        app.destroy()

    app.after(1800, shoot_ready)
    app.mainloop()


if __name__ == "__main__":
    main()
