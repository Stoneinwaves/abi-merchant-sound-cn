import ctypes
from ctypes import wintypes
import tkinter as tk
from tkinter import font


USER32 = ctypes.WinDLL("user32", use_last_error=True)
USER32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
USER32.GetAncestor.restype = wintypes.HWND
USER32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
USER32.GetWindowLongW.restype = ctypes.c_long
USER32.SetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_long)
USER32.SetWindowLongW.restype = ctypes.c_long
USER32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
USER32.MonitorFromWindow.restype = wintypes.HANDLE
USER32.SetWindowPos.argtypes = (
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.UINT,
)
USER32.SetWindowPos.restype = wintypes.BOOL


class MonitorInfo(ctypes.Structure):
    _fields_ = (
        ("size", wintypes.DWORD), ("monitor", wintypes.RECT),
        ("work", wintypes.RECT), ("flags", wintypes.DWORD),
    )


USER32.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
USER32.GetMonitorInfoW.restype = wintypes.BOOL
EX_STYLE = -20
CLICK_THROUGH = 0x20
TOOL_WINDOW = 0x80
NO_ACTIVATE = 0x08000000
TOPMOST = -1
NO_FOCUS = 0x0010 | 0x0200

GRID_COLUMNS = (
    ("1x1", "单格", "1×1"),
    ("2x1", "横 2 格", "2×1"),
    ("1x2", "竖 2 格", "1×2"),
    ("2x2", "2 × 2", "4 格"),
    ("3x2", "横 6 格", "3×2"),
    ("2x3", "竖 6 格", "2×3"),
)

KEY = "#010203"
PANEL = "#142227"
EDGE = "#54706b"
DIVIDER = "#3c514f"
TEXT = "#f1f5ee"
MUTED = "#bccac2"
RED = "#ff9f98"
GREEN = "#a9edaa"
GOLD = "#efd092"


class MerchantOverlay:
    def __init__(self, parent):
        self.parent = parent
        self.window = tk.Toplevel(parent, bg=KEY)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-transparentcolor", KEY, "-alpha", 0.88)
        self.canvas = tk.Canvas(self.window, bg=KEY, borderwidth=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.width = 960
        self.height = 178
        self.title_font = font.Font(family="Microsoft YaHei UI", size=-16, weight="bold")
        self.label_font = font.Font(family="Microsoft YaHei UI", size=-12)
        self.body_font = font.Font(family="Microsoft YaHei UI", size=-15)
        self.handle = None
        self.left = 0
        self.top = 12
        self.heading = "行商听声"
        self.columns = ()
        self.mode = None
        self.notice = "正在启动监听"
        self.other_reds = ()

    def show(self):
        monitor = USER32.MonitorFromWindow(None, 1)
        bounds = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if USER32.GetMonitorInfoW(monitor, ctypes.byref(bounds)):
            left, right = bounds.work.left, bounds.work.right
            self.width = min(self.width, right - left - 24)
            # Keep the previous 396-pixel overlay's right edge where the monitor allows it.
            prior_right = (left + right) // 2 + 198
            self.left = max(left + 12, prior_right - self.width)
            self.top = bounds.work.top + 12
        self.draw()
        self.window.wm_state("normal")
        self.window.update_idletasks()
        self.sync_window()

    def sync_window(self):
        handle = USER32.GetAncestor(self.window.winfo_id(), 2)
        if handle:
            self.handle = handle
            style = USER32.GetWindowLongW(handle, EX_STYLE)
            USER32.SetWindowLongW(handle, EX_STYLE, style | TOOL_WINDOW | NO_ACTIVATE | CLICK_THROUGH)
            self.place()

    def place(self):
        if self.handle:
            USER32.SetWindowPos(self.handle, TOPMOST, self.left, self.top, self.width, self.height, NO_FOCUS)

    def update(self, heading, columns, mode, notice, other_reds=()):
        state = (heading, tuple(columns), mode, notice, tuple(other_reds))
        if state == (self.heading, self.columns, self.mode, self.notice, self.other_reds):
            return
        self.heading, self.columns, self.mode, self.notice, self.other_reds = state
        if self.handle:
            self.draw()

    def text(self, x, y, value, face, color, anchor="nw", tags=()):
        self.canvas.create_text(x, y, text=value, anchor=anchor, font=face, fill=color, tags=tags)

    def draw(self):
        margin = 12
        column_width = (self.width - 2 * margin) / len(GRID_COLUMNS)
        rows = self.columns or ((),) * len(GRID_COLUMNS)
        available = column_width - 16
        for size in (15, 14, 13, 12, 11, 10, 9, 8):
            self.body_font.configure(size=-size)
            if all(self.body_font.measure(value) <= available for column in rows for value, _ in column):
                break
        spacing = self.body_font.metrics("linespace") + 2
        extra = self.other_reds
        row_count = max(1, *(len(column) for column in rows)) + len(extra)
        self.height = max(178, 65 + row_count * spacing)
        self.canvas.configure(width=self.width, height=self.height)
        self.canvas.delete("all")
        w, h = self.width - 1, self.height - 1
        self.canvas.create_polygon(
            1, 10, 1, 1, 10, 1, w - 10, 1, w, 1, w, 10,
            w, h - 10, w, h, w - 10, h, 10, h, 1, h, 1, h - 10,
            smooth=True, splinesteps=18, fill=PANEL, outline=EDGE,
        )
        self.text(margin, 9, self.heading, self.title_font, TEXT)
        status = {"live": "监听中", "file": "分析录音", "choosing": "选择录音", "stopping": "正在停止"}
        self.text(w - margin, 12, status.get(self.mode, "系统托盘 · 行商听声"), self.label_font, MUTED, "ne")
        self.canvas.create_line(margin, 34, w - margin, 34, fill=DIVIDER)
        if not self.columns:
            self.text(margin + 2, h - 29, self.notice, self.body_font, MUTED)
        for index, ((_, tag, hint), column) in enumerate(zip(GRID_COLUMNS, rows)):
            x = margin + column_width * index
            if index:
                bottom = h - 15 - len(extra) * spacing if self.columns else h - 46
                self.canvas.create_line(x, 39, x, bottom, fill=DIVIDER)
            self.text(x + 7, 41, tag, self.label_font, TEXT)
            self.text(x + column_width - 8, 41, hint, self.label_font, MUTED, "ne")
            if self.columns and not column:
                self.text(x + 7, 62, "无已知候选", self.body_font, MUTED)
            for row, (line, shade) in enumerate(column):
                self.text(x + 7, 62 + row * spacing, line, self.body_font, shade)
        for row, (line, shade) in enumerate(extra):
            self.text(margin + 2, h - (len(extra) - row) * spacing - 3, line, self.body_font, shade)
        self.place()
