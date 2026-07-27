#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ed2k_gui.py - ED2K LinkCreator Pro (Premium Modern GUI)
======================================================
Modern, high-performance CustomTkinter desktop interface for ed2k_hash.py.
Features:
  - Premium design layout with card-based dashboard
  - Real-time speed (MB/s) & ETA calculation
  - Multi-threaded parallel file hashing
  - Multiple export formats (ED2K, HTML, Markdown, BBCode, CSV)
  - Fast file queue with search & status filtering
  - Legacy v1.5 Bug compatibility mode toggle
  - Appearance Mode (System / Dark / Light) selector
  - Full Drag & Drop support
"""
import concurrent.futures
import math
import os
import queue
import threading
import time
from dataclasses import dataclass
from tkinter import Menu, TclError, filedialog, messagebox, ttk

import customtkinter as ctk
from tkinterdnd2 import DND_FILES, TkinterDnD

from ed2k_hash import _md4, ed2k_link, ed2k_link_buggy


ctk.set_appearance_mode("System")
ctk.set_default_color_theme("green")

APP_TITLE = "ED2K LinkCreator Pro"
APP_SIZE = (1040, 720)
POLL_INTERVAL_MS = 40

_STATUS_TEXT = {
    "waiting": "等待中",
    "hashing": "计算中...",
    "done": "已完成",
    "error": "生成失败",
    "stopped": "已停止",
}


class HashCancelled(Exception):
    """Raised when the user stops the hashing job."""


@dataclass
class FileJob:
    id: int
    path: str
    name: str
    size: int
    status: str = "waiting"  # waiting, hashing, done, error, stopped
    progress: float = 0.0
    link: str = ""
    error: str = ""


class SpeedTracker:
    """Calculates smoothed hashing speed and estimated time remaining (ETA)."""

    def __init__(self, window_size=2.0):
        self.window_size = window_size
        self.samples = []  # list of (timestamp, bytes_completed)
        self.total_bytes = 0
        self.lock = threading.Lock()

    def reset(self, total_bytes):
        with self.lock:
            self.total_bytes = total_bytes
            self.samples.clear()
            self.samples.append((time.monotonic(), 0))

    def add_progress(self, current_total_bytes):
        now = time.monotonic()
        with self.lock:
            self.samples.append((now, current_total_bytes))
            cutoff = now - self.window_size
            while len(self.samples) > 2 and self.samples[0][0] < cutoff:
                self.samples.pop(0)

    def get_speed_and_eta(self):
        with self.lock:
            if len(self.samples) < 2:
                return 0.0, 0.0
            t_first, b_first = self.samples[0]
            t_last, b_last = self.samples[-1]
            dt = t_last - t_first
            if dt <= 0.001:
                return 0.0, 0.0
            db = b_last - b_first
            speed = max(0.0, db / dt)
            remaining_bytes = max(0, self.total_bytes - b_last)
            eta = remaining_bytes / speed if speed > 0 else 0.0
            return speed, eta

    @staticmethod
    def fmt_speed(speed_bps):
        if speed_bps <= 0:
            return "0 B/s"
        units = ["B/s", "KB/s", "MB/s", "GB/s"]
        val = float(speed_bps)
        for unit in units:
            if val < 1024.0 or unit == units[-1]:
                return f"{val:.1f} {unit}" if unit != "B/s" else f"{int(val)} B/s"
            val /= 1024.0
        return f"{val:.1f} GB/s"

    @staticmethod
    def fmt_eta(eta_sec):
        if eta_sec <= 0 or math.isinf(eta_sec) or math.isnan(eta_sec):
            return "--:--"
        secs = int(eta_sec)
        m, s = divmod(secs, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"


class ED2kApp(ctk.CTk, TkinterDnD.DnDWrapper):
    """Main Application Window with Refined Aesthetic System."""

    def __init__(self):
        super().__init__()
        ttk.Style().theme_use("clam")
        self._init_dnd_runtime()

        self.title(APP_TITLE)
        self.geometry(f"{APP_SIZE[0]}x{APP_SIZE[1]}")
        self.minsize(960, 640)

        # Color Palette Tokens (Light, Dark)
        self.colors = {
            "bg_root": ("#f1f5f9", "#0b0f17"),
            "bg_sidebar": ("#ffffff", "#111827"),
            "bg_card": ("#ffffff", "#1e293b"),
            "bg_card_alt": ("#f8fafc", "#161e2e"),
            "border": ("#e2e8f0", "#334155"),
            "border_focus": ("#10b981", "#059669"),
            "text_primary": ("#0f172a", "#f8fafc"),
            "text_secondary": ("#64748b", "#94a3b8"),
            "accent": ("#10b981", "#059669"),
            "accent_hover": ("#059669", "#047857"),
            "btn_secondary": ("#f1f5f9", "#1e293b"),
            "btn_secondary_hover": ("#e2e8f0", "#334155"),
            "btn_danger": ("#fef2f2", "#451a1a"),
            "btn_danger_hover": ("#fee2e2", "#5c2424"),
            "btn_danger_text": ("#ef4444", "#fca5a5"),
        }

        # App State
        self.jobs: list[FileJob] = []
        self.jobs_by_id: dict[int, FileJob] = {}
        self.job_id_counter = 0

        self.worker_thread = None
        self._stop_flag = threading.Event()
        self.msg_queue = queue.Queue()
        self.speed_tracker = SpeedTracker()

        self.filter_text = ""
        self.filter_status = "ALL"

        self._setup_treeview_style()
        self._build_ui()
        self._register_dnd()
        self._refresh_queue_view()
        self._update_summary()
        self._poll_queue()

    def _init_dnd_runtime(self):
        try:
            from tkinterdnd2.TkinterDnD import _require

            self.TkdndVersion = _require(self)
        except Exception:
            self.TkdndVersion = None

    # ------------------------------------------------------------------ UI Layout
    def _build_ui(self):
        self.configure(fg_color=self.colors["bg_root"])
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_workspace()

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(
            self,
            fg_color=self.colors["bg_sidebar"],
            width=280,
            corner_radius=0,
            border_width=1,
            border_color=self.colors["border"],
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(6, weight=1)

        # Brand Header
        brand_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand_box.grid(row=0, column=0, padx=20, pady=(20, 16), sticky="ew")

        brand_title = ctk.CTkLabel(
            brand_box,
            text="ED2K LinkCreator",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=self.colors["text_primary"],
            anchor="w",
        )
        brand_title.grid(row=0, column=0, sticky="w")

        brand_sub = ctk.CTkLabel(
            brand_box,
            text="eMule / aMule 兼容哈希生成器 Pro",
            font=ctk.CTkFont(size=11),
            text_color=self.colors["text_secondary"],
            anchor="w",
        )
        brand_sub.grid(row=1, column=0, pady=(2, 0), sticky="w")

        # Drop Zone Card
        self.drop_zone = ctk.CTkFrame(
            sidebar,
            border_width=2,
            border_color=self.colors["border"],
            fg_color=self.colors["bg_card_alt"],
            corner_radius=10,
        )
        self.drop_zone.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="ew")
        self.drop_zone.grid_columnconfigure(0, weight=1)

        self.drop_title = ctk.CTkLabel(
            self.drop_zone,
            text="拖拽文件 / 文件夹至此",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=self.colors["text_primary"],
            anchor="center",
        )
        self.drop_title.grid(row=0, column=0, padx=12, pady=(16, 4), sticky="ew")

        self.drop_hint = ctk.CTkLabel(
            self.drop_zone,
            text="支持批量文件或整个目录递归收集",
            text_color=self.colors["text_secondary"],
            font=ctk.CTkFont(size=11),
            justify="center",
            wraplength=210,
        )
        self.drop_hint.grid(row=1, column=0, padx=12, pady=(0, 16), sticky="ew")

        # 2x2 Metric Cards Dashboard
        stats_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        stats_frame.grid(row=2, column=0, padx=16, pady=(0, 14), sticky="ew")
        stats_frame.grid_columnconfigure(0, weight=1)
        stats_frame.grid_columnconfigure(1, weight=1)

        self.count_value = self._mini_card(stats_frame, row=0, col=0, label="文件数", default="0")
        self.size_value = self._mini_card(stats_frame, row=0, col=1, label="总大小", default="0 B")
        self.speed_value = self._mini_card(stats_frame, row=1, col=0, label="当前速率", default="0 B/s")
        self.eta_value = self._mini_card(stats_frame, row=1, col=1, label="预计剩余", default="--:--")

        # Settings Card
        settings_card = ctk.CTkFrame(
            sidebar,
            fg_color=self.colors["bg_card_alt"],
            corner_radius=10,
            border_width=1,
            border_color=self.colors["border"],
        )
        settings_card.grid(row=3, column=0, padx=16, pady=(0, 14), sticky="ew")
        settings_card.grid_columnconfigure(1, weight=1)

        set_header = ctk.CTkLabel(
            settings_card,
            text="生成参数设置",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.colors["text_secondary"],
            anchor="w",
        )
        set_header.grid(row=0, column=0, columnspan=2, padx=12, pady=(10, 6), sticky="w")

        # Theme Selector
        theme_lbl = ctk.CTkLabel(settings_card, text="外观主题", font=ctk.CTkFont(size=11), text_color=self.colors["text_primary"])
        theme_lbl.grid(row=1, column=0, padx=12, pady=4, sticky="w")
        self.theme_option = self._create_styled_option_menu(
            settings_card,
            values=["跟随系统", "暗黑模式", "明亮模式"],
            command=self._on_theme_change,
            width=116,
            height=26,
        )
        self.theme_option.set("跟随系统")
        self.theme_option.grid(row=1, column=1, padx=(0, 12), pady=4, sticky="e")

        # Threads Selector
        threads_lbl = ctk.CTkLabel(settings_card, text="并发线程", font=ctk.CTkFont(size=11), text_color=self.colors["text_primary"])
        threads_lbl.grid(row=2, column=0, padx=12, pady=4, sticky="w")
        self.threads_option = self._create_styled_option_menu(
            settings_card,
            values=["1 线程", "2 线程", "4 线程", "8 线程"],
            width=116,
            height=26,
        )
        self.threads_option.set("2 线程")
        self.threads_option.grid(row=2, column=1, padx=(0, 12), pady=4, sticky="e")

        # Uppercase Switch
        self.upper_var = ctk.BooleanVar(value=False)
        self.upper_switch = ctk.CTkSwitch(
            settings_card,
            text="大写 Hash (HEX)",
            font=ctk.CTkFont(size=11),
            variable=self.upper_var,
            progress_color=self.colors["accent"][0],
        )
        self.upper_switch.grid(row=3, column=0, columnspan=2, padx=12, pady=6, sticky="w")

        # Buggy Mode Switch
        self.buggy_var = ctk.BooleanVar(value=False)
        self.buggy_switch = ctk.CTkSwitch(
            settings_card,
            text="复刻 v1.5 Bug 模式",
            font=ctk.CTkFont(size=11),
            variable=self.buggy_var,
            progress_color="#f59e0b",
        )
        self.buggy_switch.grid(row=4, column=0, columnspan=2, padx=12, pady=(0, 10), sticky="w")

        # Primary Action Buttons
        self.start_btn = ctk.CTkButton(
            sidebar,
            text="开始生成链接",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_hover"],
            command=self.on_start,
        )
        self.start_btn.grid(row=4, column=0, padx=16, pady=(0, 8), sticky="ew")

        self.stop_btn = ctk.CTkButton(
            sidebar,
            text="停止任务",
            height=34,
            state="disabled",
            fg_color=self.colors["btn_secondary"],
            hover_color=self.colors["btn_secondary_hover"],
            text_color=self.colors["text_secondary"],
            command=self.on_stop,
        )
        self.stop_btn.grid(row=5, column=0, padx=16, pady=(0, 16), sticky="new")

    def _build_workspace(self):
        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")
        workspace.grid_columnconfigure(0, weight=1)
        workspace.grid_rowconfigure(1, weight=3)
        workspace.grid_rowconfigure(4, weight=2)

        # Workspace Top Header Bar
        top_bar = ctk.CTkFrame(workspace, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.grid_columnconfigure(0, weight=1)

        ws_title = ctk.CTkLabel(
            top_bar,
            text="任务列表",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.colors["text_primary"],
            anchor="w",
        )
        ws_title.grid(row=0, column=0, sticky="w")

        top_actions = ctk.CTkFrame(top_bar, fg_color="transparent")
        top_actions.grid(row=0, column=1, sticky="e")

        self.add_file_btn = ctk.CTkButton(
            top_actions,
            text="+ 添加文件",
            width=96,
            height=30,
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_hover"],
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.on_select_files,
        )
        self.add_file_btn.grid(row=0, column=0, padx=(0, 8))

        self.add_folder_btn = ctk.CTkButton(
            top_actions,
            text="+ 添加文件夹",
            width=104,
            height=30,
            fg_color=self.colors["btn_secondary"],
            hover_color=self.colors["btn_secondary_hover"],
            text_color=self.colors["text_primary"],
            font=ctk.CTkFont(size=12),
            command=self.on_select_folder,
        )
        self.add_folder_btn.grid(row=0, column=1, padx=(0, 8))

        self.clear_btn = ctk.CTkButton(
            top_actions,
            text="清空",
            width=64,
            height=30,
            fg_color=self.colors["btn_danger"],
            hover_color=self.colors["btn_danger_hover"],
            text_color=self.colors["btn_danger_text"],
            font=ctk.CTkFont(size=12),
            command=self.on_clear,
        )
        self.clear_btn.grid(row=0, column=2)

        # 1. Queue Section
        q_card = ctk.CTkFrame(
            workspace,
            fg_color=self.colors["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=self.colors["border"],
        )
        q_card.grid(row=1, column=0, pady=(10, 12), sticky="nsew")
        q_card.grid_columnconfigure(0, weight=1)
        q_card.grid_rowconfigure(1, weight=1)

        # Queue Sub-Header (Search & Filter)
        q_sub = ctk.CTkFrame(q_card, fg_color="transparent", height=38)
        q_sub.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")
        q_sub.grid_columnconfigure(0, weight=1)

        self.search_entry = ctk.CTkEntry(
            q_sub,
            placeholder_text="搜索文件名或路径...",
            width=220,
            height=28,
            border_width=1,
            border_color=self.colors["border"],
            fg_color=self.colors["bg_card_alt"],
        )
        self.search_entry.grid(row=0, column=0, sticky="w")
        self.search_entry.bind("<KeyRelease>", self._on_search_change)

        self.status_filter = ctk.CTkSegmentedButton(
            q_sub,
            values=["全部", "等待", "完成", "错误"],
            height=28,
            fg_color=self.colors["btn_secondary"],
            selected_color=self.colors["accent"],
            selected_hover_color=self.colors["accent_hover"],
            unselected_color=self.colors["btn_secondary"],
            unselected_hover_color=self.colors["btn_secondary_hover"],
            text_color=self.colors["text_primary"],
            command=self._on_status_filter_change,
        )
        self.status_filter.set("全部")
        self.status_filter.grid(row=0, column=1, sticky="e")

        tree_frame = ctk.CTkFrame(q_card, fg_color="transparent")
        tree_frame.grid(row=1, column=0, padx=6, pady=(0, 6), sticky="nsew")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        self.queue_tree = ttk.Treeview(
            tree_frame,
            columns=("name", "size", "status"),
            show="headings",
            selectmode="extended",
            style="Queue.Treeview",
        )
        self.queue_tree.heading("name", text="文件名", anchor="w")
        self.queue_tree.heading("size", text="大小", anchor="e")
        self.queue_tree.heading("status", text="状态", anchor="center")
        self.queue_tree.column("name", width=400, minwidth=150)
        self.queue_tree.column("size", width=100, minwidth=80, anchor="e")
        self.queue_tree.column("status", width=80, minwidth=60, anchor="center")

        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.queue_tree.yview)
        self.queue_tree.configure(yscrollcommand=tree_scroll.set)
        self.queue_tree.grid(row=0, column=0, sticky="nsew")
        tree_scroll.grid(row=0, column=1, sticky="ns")

        self.queue_tree.bind("<Delete>", self._on_tree_delete)
        self.queue_tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self._tree_menu = Menu(self, tearoff=0)
        self._tree_menu.add_command(label="删除选中项", command=self._on_tree_delete)
        self.queue_tree.bind("<Button-3>", self._on_tree_right_click)

        self._configure_tree_tags()

        # 2. Overall Progress Section
        prog_panel = ctk.CTkFrame(workspace, fg_color="transparent")
        prog_panel.grid(row=2, column=0, pady=(0, 12), sticky="ew")
        prog_panel.grid_columnconfigure(0, weight=1)

        prog_header = ctk.CTkFrame(prog_panel, fg_color="transparent")
        prog_header.grid(row=0, column=0, sticky="ew")
        prog_header.grid_columnconfigure(1, weight=1)

        self.current_label = ctk.CTkLabel(
            prog_header,
            text="就绪",
            text_color=self.colors["text_secondary"],
            font=ctk.CTkFont(size=12),
            anchor="w",
        )
        self.current_label.grid(row=0, column=0, sticky="w")

        self.pct_label = ctk.CTkLabel(
            prog_header,
            text="0%",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.colors["accent"][0],
            anchor="e",
        )
        self.pct_label.grid(row=0, column=1, sticky="e")

        self.progress = ctk.CTkProgressBar(
            prog_panel,
            height=8,
            progress_color=self.colors["accent"],
            fg_color=self.colors["border"],
        )
        self.progress.set(0)
        self.progress.grid(row=1, column=0, pady=(4, 0), sticky="ew")

        # 3. Result Section Card
        res_card = ctk.CTkFrame(
            workspace,
            fg_color=self.colors["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=self.colors["border"],
        )
        res_card.grid(row=4, column=0, sticky="nsew")
        res_card.grid_columnconfigure(0, weight=1)
        res_card.grid_rowconfigure(1, weight=1)

        res_sub = ctk.CTkFrame(res_card, fg_color="transparent", height=38)
        res_sub.grid(row=0, column=0, padx=14, pady=(10, 6), sticky="ew")
        res_sub.grid_columnconfigure(0, weight=1)

        res_title = ctk.CTkLabel(
            res_sub,
            text="生成结果 preview",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=self.colors["text_primary"],
        )
        res_title.grid(row=0, column=0, sticky="w")

        res_actions = ctk.CTkFrame(res_sub, fg_color="transparent")
        res_actions.grid(row=0, column=1, sticky="e")

        res_fmt_lbl = ctk.CTkLabel(res_actions, text="格式:", font=ctk.CTkFont(size=11), text_color=self.colors["text_secondary"])
        res_fmt_lbl.grid(row=0, column=0, padx=(0, 6))

        self.format_option = self._create_styled_option_menu(
            res_actions,
            values=["Standard ED2K", "HTML (<a href>)", "Markdown ([title])", "BBCode ([url])", "CSV 明细"],
            command=self._on_format_change,
            width=140,
            height=28,
        )
        self.format_option.set("Standard ED2K")
        self.format_option.grid(row=0, column=1, padx=(0, 8))

        self.save_btn = ctk.CTkButton(
            res_actions,
            text="保存结果",
            width=88,
            height=28,
            state="disabled",
            fg_color=self.colors["btn_secondary"],
            hover_color=self.colors["btn_secondary_hover"],
            text_color=self.colors["text_primary"],
            font=ctk.CTkFont(size=11),
            command=self.on_save,
        )
        self.save_btn.grid(row=0, column=2, padx=(0, 8))

        self.copy_btn = ctk.CTkButton(
            res_actions,
            text="复制全部链接",
            width=100,
            height=28,
            state="disabled",
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_hover"],
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.on_copy,
        )
        self.copy_btn.grid(row=0, column=3)

        self.result_text = ctk.CTkTextbox(
            res_card,
            wrap="none",
            border_width=0,
            fg_color="transparent",
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        self.result_text.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="nsew")
        self.result_text.insert("1.0", "生成的 ED2K 链接将集中显示在此区域...")
        self.result_text.configure(state="disabled")

    def _mini_card(self, parent, row, col, label, default):
        card = ctk.CTkFrame(
            parent,
            fg_color=self.colors["bg_card_alt"],
            corner_radius=8,
            border_width=1,
            border_color=self.colors["border"],
        )
        card.grid(row=row, column=col, padx=4 if col == 1 else (0, 4), pady=4, sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        cap = ctk.CTkLabel(
            card,
            text=label,
            font=ctk.CTkFont(size=10),
            text_color=self.colors["text_secondary"],
            anchor="w",
        )
        cap.grid(row=0, column=0, padx=10, pady=(6, 0), sticky="ew")

        val = ctk.CTkLabel(
            card,
            text=default,
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=self.colors["text_primary"],
            anchor="w",
        )
        val.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="ew")
        return val

    def _create_styled_option_menu(self, parent, values, command=None, width=120, height=28):
        return ctk.CTkOptionMenu(
            parent,
            values=values,
            command=command,
            width=width,
            height=height,
            fg_color=self.colors["btn_secondary"],
            button_color=self.colors["btn_secondary_hover"],
            button_hover_color=self.colors["border"],
            text_color=self.colors["text_primary"],
            dropdown_fg_color=self.colors["bg_card"],
            dropdown_hover_color=self.colors["accent"][0],
            dropdown_text_color=self.colors["text_primary"],
            font=ctk.CTkFont(size=11),
            dropdown_font=ctk.CTkFont(size=11),
            corner_radius=6,
        )

    def _register_dnd(self):
        registered = False
        for target in (self, self.drop_zone, self.queue_tree):
            try:
                target.drop_target_register(DND_FILES)
                target.dnd_bind("<<Drop>>", self.on_drop)
                target.dnd_bind("<<DropEnter>>", self._on_drop_enter)
                target.dnd_bind("<<DropLeave>>", self._on_drop_leave)
                registered = True
            except (TclError, AttributeError):
                continue
        if not registered:
            self.drop_title.configure(text="拖拽离线")
            self.drop_hint.configure(text="请使用右上角按钮添加文件")

    def _on_drop_enter(self, event):
        self.drop_zone.configure(border_color=self.colors["accent"][0])
        return getattr(event, "action", "copy")

    def _on_drop_leave(self, _event):
        self.drop_zone.configure(border_color=self.colors["border"])

    def _on_theme_change(self, choice):
        mapping = {"跟随系统": "System", "暗黑模式": "Dark", "明亮模式": "Light"}
        ctk.set_appearance_mode(mapping.get(choice, "System"))
        self._setup_treeview_style()
        self._configure_tree_tags()

    # ------------------------------------------------------------- Event Handlers
    def on_select_files(self):
        paths = filedialog.askopenfilenames(title="选择要计算 ED2K 的文件", initialdir=os.getcwd())
        self._add_files(paths)

    def on_select_folder(self):
        folder = filedialog.askdirectory(title="选择文件夹", initialdir=os.getcwd())
        if folder:
            self._add_files(self._collect_folder_files(folder))

    def on_drop(self, event):
        paths = self._parse_dnd_data(event.data)
        expanded = []
        for path in paths:
            if os.path.isdir(path):
                expanded.extend(self._collect_folder_files(path))
            else:
                expanded.append(path)
        self._add_files(expanded)
        self._on_drop_leave(event)
        return getattr(event, "action", "copy")

    def _on_search_change(self, _event=None):
        self.filter_text = self.search_entry.get().strip().lower()
        self._refresh_queue_view()

    def _on_status_filter_change(self, choice):
        mapping = {"全部": "ALL", "等待": "waiting", "完成": "done", "错误": "error"}
        self.filter_status = mapping.get(choice, "ALL")
        self._refresh_queue_view()

    def _on_format_change(self, _choice=None):
        self._update_result_text_display()

    def on_start(self):
        waiting_jobs = [j for j in self.jobs if j.status != "done"]
        if not waiting_jobs:
            if not self.jobs:
                messagebox.showinfo("提示", "请先添加要生成链接的文件。")
            else:
                messagebox.showinfo("提示", "队列中的所有文件均已生成完成。")
            return

        if self._is_running():
            return

        self._stop_flag.clear()
        self._set_running_state(True)

        total_bytes = sum(j.size for j in waiting_jobs)
        self.speed_tracker.reset(total_bytes)

        t_str = self.threads_option.get().split()[0]
        max_workers = int(t_str) if t_str.isdigit() else 2

        upper = self.upper_var.get()
        buggy = self.buggy_var.get()

        self.worker_thread = threading.Thread(
            target=self._worker,
            args=(waiting_jobs, max_workers, upper, buggy),
            daemon=True,
        )
        self.worker_thread.start()

    def on_stop(self):
        self._stop_flag.set()
        self.current_label.configure(text="正在停止计算...")
        self.stop_btn.configure(state="disabled")

    def on_copy(self):
        text = self._build_formatted_results()
        if not text:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            done_count = sum(1 for j in self.jobs if j.status == "done")
            messagebox.showinfo("成功", f"已复制 {done_count} 条链接到剪贴板！")
        except TclError:
            messagebox.showerror("错误", "无法访问系统剪贴板。")

    def on_save(self):
        text = self._build_formatted_results()
        if not text:
            return
        fmt = self.format_option.get()
        ext = ".csv" if "CSV" in fmt else (".html" if "HTML" in fmt else ".txt")
        path = filedialog.asksaveasfilename(
            title="保存生成结果",
            initialfile=f"ed2k-links{ext}",
            defaultextension=ext,
            filetypes=(("Text/Formatted files", f"*{ext}"), ("All files", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.write("\n")
            messagebox.showinfo("成功", f"结果已成功保存至:\n{path}")
        except OSError as exc:
            messagebox.showerror("保存失败", str(exc))

    def on_clear(self):
        if self._is_running():
            self.on_stop()
        for job_id in list(self.jobs_by_id.keys()):
            self.queue_tree.delete(str(job_id))
        self.jobs.clear()
        self.jobs_by_id.clear()
        self.speed_tracker.reset(0)
        self._clear_results_display()
        self.progress.set(0)
        self.pct_label.configure(text="0%")
        self.current_label.configure(text="就绪")
        self.speed_value.configure(text="0 B/s")
        self.eta_value.configure(text="--:--")
        self._update_summary()

    # ------------------------------------------------------------- Helpers & Processing
    def _add_files(self, paths):
        if not paths or self._is_running():
            return

        existing_paths = {j.path for j in self.jobs}
        added = 0

        for path in paths:
            norm_path = os.path.normpath(path)
            if norm_path in existing_paths:
                continue
            if not os.path.isfile(norm_path):
                continue

            try:
                size = os.path.getsize(norm_path)
            except OSError:
                continue

            self.job_id_counter += 1
            job = FileJob(
                id=self.job_id_counter,
                path=norm_path,
                name=os.path.basename(norm_path),
                size=size,
            )
            self.jobs.append(job)
            self.jobs_by_id[job.id] = job
            self.queue_tree.insert(
                "", "end", iid=str(job.id),
                values=(job.name, self._fmt_size(job.size), "等待中"),
                tags=("waiting",),
            )
            existing_paths.add(norm_path)
            added += 1

        if added > 0:
            self._refresh_queue_view()
            self._update_summary()

    def _remove_job(self, job_id):
        if self._is_running():
            return
        if job_id in self.jobs_by_id:
            job = self.jobs_by_id.pop(job_id)
            self.jobs.remove(job)
            self.queue_tree.delete(str(job_id))
            self._update_summary()
            self._update_result_text_display()

    @staticmethod
    def _collect_folder_files(folder):
        files = []
        for root, _dirnames, filenames in os.walk(folder):
            filenames.sort()
            for filename in filenames:
                files.append(os.path.join(root, filename))
        return files

    # ------------------------------------------------------------- Queue View Engine
    def _refresh_queue_view(self):
        """Apply search/status filter to the queue tree (detach/reattach, no widget recreation)."""
        for iid in self.queue_tree.get_children(""):
            self.queue_tree.detach(iid)
        for job in self.jobs:
            if self._job_matches_filter(job):
                self.queue_tree.reattach(str(job.id), "", "end")

    def _job_matches_filter(self, job):
        """Check if a job matches the current search text and status filter."""
        if self.filter_status != "ALL" and job.status != self.filter_status:
            return False
        if self.filter_text and self.filter_text not in job.name.lower() and self.filter_text not in job.path.lower():
            return False
        return True

    def _update_job_status_widget(self, job_id):
        """Update a single job's status in the tree."""
        if job_id in self.jobs_by_id:
            job = self.jobs_by_id[job_id]
            text = _STATUS_TEXT.get(job.status, "等待中")
            try:
                self.queue_tree.set(str(job_id), "status", text)
                self.queue_tree.item(str(job_id), tags=(job.status,))
            except TclError:
                pass

    def _setup_treeview_style(self):
        """Configure ttk style for the queue Treeview."""
        style = ttk.Style()
        mode = ctk.get_appearance_mode()
        idx = 1 if mode == "Dark" else 0

        bg = self.colors["bg_card"][idx]
        fg = self.colors["text_primary"][idx]
        alt_bg = self.colors["bg_card_alt"][idx]
        sel_bg = self.colors["accent"][idx]
        border = self.colors["border"][idx]

        style.configure("Queue.Treeview",
            background=bg, foreground=fg, fieldbackground=bg,
            rowheight=30, font=("Segoe UI", 11), borderwidth=0,
        )
        style.configure("Queue.Treeview.Heading",
            background=alt_bg, foreground=fg, relief="flat",
            font=("Segoe UI", 11, "bold"), borderwidth=1,
        )
        style.map("Queue.Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", "#ffffff")],
        )

    def _configure_tree_tags(self):
        """Apply status-based coloring to tree tags."""
        mode = ctk.get_appearance_mode()
        idx = 1 if mode == "Dark" else 0
        self.queue_tree.tag_configure("waiting", foreground=("#64748b", "#94a3b8")[idx])
        self.queue_tree.tag_configure("hashing", foreground=("#0284c7", "#38bdf8")[idx])
        self.queue_tree.tag_configure("done", foreground=("#059669", "#34d399")[idx])
        self.queue_tree.tag_configure("error", foreground=("#dc2626", "#f87171")[idx])
        self.queue_tree.tag_configure("stopped", foreground=("#d97706", "#fbbf24")[idx])

    def _on_tree_delete(self, _event=None):
        """Handle Delete key or context menu delete."""
        if self._is_running():
            return
        for iid in self.queue_tree.selection():
            job_id = int(iid)
            if job_id in self.jobs_by_id:
                job = self.jobs_by_id.pop(job_id)
                self.jobs.remove(job)
                self.queue_tree.delete(iid)
        self._update_summary()
        self._update_result_text_display()

    def _on_tree_select(self, _event=None):
        """Show selected file path when idle."""
        if self._is_running():
            return
        selected = self.queue_tree.selection()
        if selected:
            job_id = int(selected[0])
            if job_id in self.jobs_by_id:
                self.current_label.configure(
                    text=self._ellipsize(self.jobs_by_id[job_id].path, 100)
                )

    def _on_tree_right_click(self, event):
        """Show context menu on right-click."""
        if self._is_running():
            return
        iid = self.queue_tree.identify_row(event.y)
        if iid:
            self.queue_tree.selection_set(iid)
            self._tree_menu.tk_popup(event.x_root, event.y_root)

    # ------------------------------------------------------------- Worker Thread & Parallel Hashing
    def _worker(self, jobs_to_process, max_workers, upper, buggy):
        total_queued_bytes = sum(j.size for j in jobs_to_process)
        completed_bytes_map = {}
        completed_lock = threading.Lock()

        def get_total_done_bytes():
            with completed_lock:
                return sum(completed_bytes_map.values())

        def process_single_job(job: FileJob):
            if self._stop_flag.is_set():
                job.status = "stopped"
                self.msg_queue.put(("job_update", job.id))
                return

            job.status = "hashing"
            self.msg_queue.put(("job_update", job.id))

            last_cb_bytes = 0

            def progress_cb(done_bytes, _file_size):
                nonlocal last_cb_bytes
                if self._stop_flag.is_set():
                    raise HashCancelled()
                with completed_lock:
                    completed_bytes_map[job.id] = done_bytes
                delta = done_bytes - last_cb_bytes
                if delta >= 512 * 1024 or done_bytes == job.size:
                    last_cb_bytes = done_bytes
                    total_done = get_total_done_bytes()
                    self.msg_queue.put(("progress", job.name, total_done, total_queued_bytes))

            try:
                if buggy:
                    link = ed2k_link_buggy(job.path, progress_cb=progress_cb)
                    if upper:
                        parts = link.split("|")
                        if len(parts) >= 5:
                            parts[4] = parts[4].upper()
                            link = "|".join(parts)
                else:
                    if job.size == 0:
                        digest = _md4(b"").hex()
                        if upper:
                            digest = digest.upper()
                        link = f"ed2k://|file|{job.name}|0|{digest}|/"
                    else:
                        link = ed2k_link(job.path, progress_cb=progress_cb, upper=upper)

                with completed_lock:
                    completed_bytes_map[job.id] = job.size
                job.link = link
                job.status = "done"
                self.msg_queue.put(("job_done", job.id, link, get_total_done_bytes(), total_queued_bytes))
            except HashCancelled:
                job.status = "stopped"
                self.msg_queue.put(("job_update", job.id))
            except Exception as exc:
                with completed_lock:
                    completed_bytes_map[job.id] = job.size
                job.error = str(exc)
                job.status = "error"
                self.msg_queue.put(("job_error", job.id, str(exc), get_total_done_bytes(), total_queued_bytes))

        if max_workers > 1 and len(jobs_to_process) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(process_single_job, job) for job in jobs_to_process]
                for future in concurrent.futures.as_completed(futures):
                    if self._stop_flag.is_set():
                        break
        else:
            for job in jobs_to_process:
                if self._stop_flag.is_set():
                    break
                process_single_job(job)

        self.msg_queue.put(("finished",))

    # ------------------------------------------------------------- GUI Message Loop Polling
    def _poll_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                self._handle_msg(msg)
        except queue.Empty:
            pass

        if self._is_running():
            speed, eta = self.speed_tracker.get_speed_and_eta()
            self.speed_value.configure(text=SpeedTracker.fmt_speed(speed))
            self.eta_value.configure(text=SpeedTracker.fmt_eta(eta))

        self.after(POLL_INTERVAL_MS, self._poll_queue)

    def _handle_msg(self, msg):
        kind = msg[0]
        if kind == "job_update":
            _, job_id = msg
            self._update_job_status_widget(job_id)
        elif kind == "progress":
            _, name, done_b, total_b = msg
            self.speed_tracker.add_progress(done_b)
            ratio = done_b / total_b if total_b > 0 else 1.0
            pct = int(ratio * 100)
            self.progress.set(ratio)
            self.pct_label.configure(text=f"{pct}%")
            self.current_label.configure(text=f"正在计算: {self._ellipsize(name, 75)}")
        elif kind in ("job_done", "job_error"):
            _, job_id, _, done_b, total_b = msg
            self._update_job_status_widget(job_id)
            self.speed_tracker.add_progress(done_b)
            ratio = done_b / total_b if total_b > 0 else 1.0
            pct = int(ratio * 100)
            self.progress.set(ratio)
            self.pct_label.configure(text=f"{pct}%")
            self._update_summary()
            self._update_result_text_display()
        elif kind == "finished":
            self._finish()

    def _finish(self):
        self._set_running_state(False)
        done_count = sum(1 for j in self.jobs if j.status == "done")
        err_count = sum(1 for j in self.jobs if j.status == "error")

        if self._stop_flag.is_set():
            self.current_label.configure(text="已停止计算任务")
        else:
            self.progress.set(1.0)
            self.pct_label.configure(text="100%")
            self.current_label.configure(text=f"处理完成: 成功 {done_count} 个, 失败 {err_count} 个")

        self.speed_value.configure(text="0 B/s")
        self.eta_value.configure(text="00:00")
        self._update_summary()
        self._update_result_text_display()

    # ------------------------------------------------------------- Result Formatting
    def _build_formatted_results(self):
        done_jobs = [j for j in self.jobs if j.status == "done" and j.link]
        if not done_jobs:
            return ""

        fmt = self.format_option.get()

        if "HTML" in fmt:
            lines = [f'<a href="{j.link}">{j.name}</a>' for j in done_jobs]
        elif "Markdown" in fmt:
            lines = [f'[{j.name}]({j.link})' for j in done_jobs]
        elif "BBCode" in fmt:
            lines = [f'[url={j.link}]{j.name}[/url]' for j in done_jobs]
        elif "CSV" in fmt:
            lines = ["Filename,Size,ED2K_Link"]
            for j in done_jobs:
                safe_name = f'"{j.name}"' if "," in j.name else j.name
                lines.append(f"{safe_name},{j.size},{j.link}")
        else:
            lines = [j.link for j in done_jobs]

        return "\n".join(lines)

    def _update_result_text_display(self):
        text = self._build_formatted_results()
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        if text:
            self.result_text.insert("1.0", text)
        else:
            self.result_text.insert("1.0", "生成的 ED2K 链接将集中显示在此区域...")
        self.result_text.configure(state="disabled")

    def _clear_results_display(self):
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", "生成的 ED2K 链接将集中显示在此区域...")
        self.result_text.configure(state="disabled")

    # ------------------------------------------------------------- UI State Sync
    def _update_summary(self):
        total_size = sum(j.size for j in self.jobs)
        done_jobs = [j for j in self.jobs if j.status == "done"]
        has_results = len(done_jobs) > 0 and not self._is_running()

        self.count_value.configure(text=str(len(self.jobs)))
        self.size_value.configure(text=self._fmt_size(total_size))

        self.save_btn.configure(state="normal" if has_results else "disabled")
        self.copy_btn.configure(state="normal" if has_results else "disabled")

    def _set_running_state(self, running):
        state = "disabled" if running else "normal"
        self.start_btn.configure(state=state, text="计算中..." if running else "开始生成链接")
        self.add_file_btn.configure(state=state)
        self.add_folder_btn.configure(state=state)
        self.clear_btn.configure(state=state)
        self.threads_option.configure(state=state)
        self.upper_switch.configure(state=state)
        self.buggy_switch.configure(state=state)
        self.stop_btn.configure(state="normal" if running else "disabled")

    def _parse_dnd_data(self, data):
        try:
            return list(self.tk.splitlist(data))
        except Exception:
            return self._parse_dnd_data_fallback(data)

    @staticmethod
    def _parse_dnd_data_fallback(data):
        paths = []
        token = []
        in_brace = False
        for char in data:
            if char == "{":
                in_brace = True
                continue
            if char == "}" and in_brace:
                in_brace = False
                paths.append("".join(token).strip())
                token = []
                continue
            if char.isspace() and not in_brace:
                if token:
                    paths.append("".join(token).strip())
                    token = []
                continue
            token.append(char)
        if token:
            paths.append("".join(token).strip())
        return paths

    @staticmethod
    def _fmt_size(size):
        n = float(size)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or unit == "TB":
                return f"{int(n)} B" if unit == "B" else f"{n:.2f} {unit}"
            n /= 1024
        return f"{n:.2f} TB"

    @staticmethod
    def _ellipsize(text, limit):
        if len(text) <= limit:
            return text
        if limit <= 3:
            return text[:limit]
        return text[: limit - 3] + "..."

    def _is_running(self):
        return self.worker_thread is not None and self.worker_thread.is_alive()

    def destroy(self):
        self._stop_flag.set()
        super().destroy()


def main():
    app = ED2kApp()
    app.mainloop()


if __name__ == "__main__":
    main()
