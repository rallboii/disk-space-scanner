"""Windows desktop controller. Only the Tk thread touches widgets."""

from __future__ import annotations

import ctypes
import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from disk_space_scanner.preferences import Preferences, settings_path
from disk_space_scanner.quick_settings import QuickSettings
from disk_space_scanner.result_table import ResultTable
from disk_space_scanner.results import Results, write_csv
from disk_space_scanner.scanner import (
    UNITS,
    Match,
    Progress,
    format_size,
    normalize_path,
    scan,
    threshold_bytes,
)
from disk_space_scanner.theme import DARK, LIGHT, title_bar
from disk_space_scanner.widgets import (
    ASSETS,
    Button,
    Field,
    HoverTips,
    Panel,
    configure_scale,
    face,
    label,
    picture,
    px,
)

TITLE = "Disk Space Scanner"
PAGE_SIZE = 200
HELP = """Choose a drive, type a path or browse to a folder. The scanner compares each item with the size you enter. An exact tie is excluded.

Hide parent folders
If a folder and one of its subfolders both qualify, only the subfolder appears. Clear the checkbox to see every qualifying folder. Parent sizes include child sizes.

Files and folders
Both views use the same scan. Filter by any part of a name or path. Select a heading to sort. Export CSV saves all filtered rows across all pages in the current view.

Sizes and access
Sizes are logical file lengths (1 GB = 1,024 MB). Shared hard links can count more than once. Compressed or cloud files can use less space on disk. Links and junctions inside the scan are skipped. Click the skipped count for details.

Shortcuts
Ctrl+O   Browse       Ctrl+F   Filter       Ctrl+C   Copy selected path
Enter or double-click   Show in Explorer       Esc   Close settings, clear the active filter or stop a scan\nCtrl+,   Quick settings"""


def drives():
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return [f"{chr(65 + i)}:\\" for i in range(26) if mask & (1 << i)]


def quick_locations():
    """Respect redirected Windows folders, including OneDrive locations."""
    import winreg

    names = (
        ("Downloads", "\ue896", "{374DE290-123F-4565-9164-39C4925E467B}"),
        ("Desktop", "\ue7f4", "Desktop"),
        ("Documents", "\ue8a5", "Personal"),
        ("Videos", "\ue714", "My Video"),
    )
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    for name, icon, value in names:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as folders:
                path = os.path.expandvars(winreg.QueryValueEx(folders, value)[0])
        except OSError:
            path = os.path.join(os.path.expanduser("~"), name)
        yield name, icon, path


def run_worker(path: str, limit: int, stop: threading.Event, messages: queue.SimpleQueue):
    """Batch matches so a fast scan cannot flood the event loop."""
    batch: list[Match] = []

    def send(stats: Progress):
        messages.put((stats, batch.copy()))
        batch.clear()

    try:
        send(scan(path, limit, batch.append, stop, send))
    except (OSError, ValueError) as exc:
        messages.put(exc)
    finally:
        messages.put(None)


class Window:
    def __init__(self, root: tk.Tk, *, config_path=None):
        self.root = root
        configure_scale(root)
        root.title(TITLE)
        root.iconbitmap(str(ASSETS / "scanner.ico"))
        self.config_path = config_path or settings_path()
        self.prefs = Preferences.load(self.config_path)
        self.settings_panel = None
        self.tips = HoverTips(root, lambda: self.prefs.tips)
        self.places = list(quick_locations())
        self.inputs_at_scan = None
        self.save_warning = False
        root.geometry(
            f"{min(px(1080), root.winfo_screenwidth() - px(50))}x{min(px(760), root.winfo_screenheight() - px(100))}"
        )
        root.minsize(px(840), px(550))
        self.images = {
            key: picture(key, width)
            for key, width in [
                ("logo", 40),
                ("ready", 108),
                ("ready_dark", 108),
                ("folder", 18),
                ("file", 18),
                ("checked", 16),
                ("unchecked", 16),
            ]
        }
        self.location = tk.StringVar(value=os.environ.get("SYSTEMDRIVE", "C:") + "\\")
        self.amount = tk.StringVar(value=self.prefs.amount)
        self.unit = tk.StringVar(value=self.prefs.unit)
        self.query = tk.StringVar()
        self.deepest = tk.BooleanVar(value=True)
        self.folders = True
        self.column = "Size"
        self.descending = True
        self.page = 0
        self.results = Results()
        self.rows: list[Match] = []
        self.stats: Progress | None = None
        self.running = False
        self.failure = ""
        self.scope = ""
        self.filter_job = None
        self.notice_job = None
        self._layout()
        self.query.trace_add("write", self.queue_filter)
        for value in (self.location, self.amount, self.unit):
            value.trace_add("write", self.input_changed)
        root.bind("<Control-o>", self.browse)
        root.bind("<Control-f>", self.focus_filter)
        root.bind("<Control-comma>", self.toggle_settings)
        root.bind("<Escape>", self.escape)
        root.bind("<ButtonPress-1>", self.dismiss_settings, add=True)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _layout(self):
        self.root.palette = self.c = DARK if self.prefs.dark else LIGHT
        self.root.configure(bg=self.c.background)
        title_bar(self.root, self.prefs.dark)
        self.view = tk.Frame(self.root, bg=self.c.background)
        self.view.pack(fill="both", expand=True)
        self._header()
        self._controls()
        self._status()
        self._results_panel()
        self._bindings()
        self.refresh()

    def toggle_settings(self, event=None):
        if self.settings_panel:
            self.close_settings()
        else:
            self.show_settings()
        return "break"

    def show_settings(self, focus="dark"):
        self.tips.hide()
        self.settings_panel = QuickSettings(
            self.root, self.prefs, self.change_setting, self.close_settings
        )
        panel = self.settings_panel
        panel.rows.get(focus, panel.reset).focus_set()

    def close_settings(self, *, restore_focus=True):
        if self.settings_panel:
            self.settings_panel.destroy()
            self.settings_panel = None
            if restore_focus:
                self.settings_btn.focus_set()

    def dismiss_settings(self, event):
        if (
            self.settings_panel
            and event.widget != self.settings_btn
            and str(event.widget).startswith(str(self.view))
        ):
            self.close_settings(restore_focus=False)

    def focus_filter(self, event=None):
        self.close_settings()
        return self.search.select_all()

    def escape(self, event=None):
        if self.settings_panel:
            self.close_settings()
        elif self.running:
            self.stop()
        elif self.query.get():
            self.search.clear()

    def save_preferences(self):
        try:
            self.prefs.save(self.config_path)
        except OSError:
            if not self.save_warning:
                self.save_warning = True
                messagebox.showwarning(
                    "Settings unavailable",
                    "Your changes apply for this session. Windows could not save the settings file.",
                    parent=self.root,
                )

    def change_setting(self, name):
        self.tips.hide()
        if name == "reset":
            self.prefs = Preferences()
        else:
            setattr(self.prefs, name, not getattr(self.prefs, name))
            if name == "remember_size":
                self.prefs.remember(self.amount.get(), self.unit.get())
        self.save_preferences()
        if name in ("dark", "large_results", "reset"):
            self.restyle(name)
        else:
            self.settings_panel.paint_switch(name)
            self.settings_panel.rows[name].focus_set()
        return "break"

    def restyle(self, focus):
        """Rebuild the view while keeping the worker, results and selection alive."""
        selected = self.tree.selection()
        scroll = self.tree.yview()[0]
        self.close_settings()
        self.progress.stop()
        self.view.destroy()
        self._layout()
        if self.running:
            self._set_running(True)
            if self.cancel.is_set():
                self.stop()
        if self.inputs_at_scan:
            self.update_status()
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
            self.tree.focus(selected[0])
            self.selection_changed()
        self.tree.yview_moveto(scroll)
        self.source.entry.xview_moveto(1)
        self.show_settings(focus)

    def input_changed(self, *args):
        if not self.inputs_at_scan:
            self.show_empty()
        elif not self.running:
            self.update_status()

    def inputs(self):
        return self.location.get(), self.amount.get(), self.unit.get()

    def _header(self):
        bar = tk.Frame(self.view, bg=self.c.background)
        bar.pack(fill="x", padx=px(26), pady=(px(20), px(17)))
        label(bar, image=self.images["logo"]).pack(side="left")
        label(bar, TITLE, size=24, bold=True).pack(side="left", padx=px(12))
        self.settings_btn = Button(
            bar,
            "Quick settings",
            self.toggle_settings,
            icon="\ue713",
            height=38,
            tip="Change theme, text size, saved size limit and tips (Ctrl + comma)",
        )
        self.settings_btn.pack(side="right")
        Button(
            bar,
            "Help",
            lambda: self.details("How it works", HELP),
            icon="\ue897",
            tip="How scanning works and keyboard shortcuts",
            kind="quiet",
        ).pack(side="right", padx=px(10))

    def _controls(self):
        panel = Panel(self.view, height=px(146))
        panel.pack(fill="x", padx=px(24))
        body = panel.body
        body.columnconfigure(0, weight=1)
        label(body, "Drive or folder", bold=True).grid(
            row=0, column=0, sticky="w", padx=px(18), pady=(px(13), px(7))
        )
        label(body, "Find items larger than", bold=True).grid(
            row=0, column=2, columnspan=2, sticky="w", pady=(px(13), px(7))
        )
        self.source = Field(body, self.location, icon="\ue7b8", choices=drives)
        self.source.grid(row=1, column=0, sticky="ew", padx=(px(18), px(8)))
        self.browse_btn = Button(
            body,
            "Choose folder",
            self.browse,
            tip="Browse for a folder to scan (Ctrl + O)",
            icon=self.images["folder"],
            height=40,
        )
        self.browse_btn.grid(row=1, column=1, padx=(0, px(24)))
        self.number = Field(body, self.amount, width=84)
        self.number.grid(row=1, column=2, padx=(0, px(6)))
        self.units = Field(body, self.unit, width=76, choices=lambda: UNITS, readonly=True)
        self.units.grid(row=1, column=3)
        self.action = Button(
            body, "Start scan", self.toggle, icon="\ue768", kind="primary", width=148, height=40
        )
        self.action.grid(row=1, column=4, padx=(px(24), px(18)))
        self.source.tip = lambda e: (
            self.location.get() + "\nPaste a folder path or use the arrow to pick a drive."
        )
        self.number.tip = (
            "Only items larger than this size will appear. Decimal sizes like 0.5 work too."
        )
        self.units.tip = "Choose KB, MB, GB or TB."
        self.action.tip = "Scan this location for large folders and files. Nothing will be deleted."
        quick = tk.Frame(body, bg=self.c.panel)
        quick.grid(row=2, column=0, columnspan=5, sticky="w", padx=px(18), pady=(px(9), 0))
        label(quick, "Quick access", color=self.c.muted, size=13).pack(side="left", padx=(0, px(6)))
        self.shortcuts = []
        for name, icon, path in self.places:
            button = Button(
                quick,
                name,
                lambda p=path: self.choose_path(p),
                icon=icon,
                kind="link",
                height=32,
                tip=f"Select {name} as the scan location.\n{path}",
            )
            button.pack(side="left", padx=px(2))
            self.shortcuts.append(button)
        for control in (self.source, self.number):
            control.entry.bind("<Return>", lambda e: self.start())

    def _status(self):
        line = tk.Frame(self.view, bg=self.c.background)
        line.pack(side="bottom", fill="x", padx=px(27), pady=px(12))
        self.dot = label(line, "●", color=self.c.success, size=12)
        self.dot.pack(side="left", padx=(0, px(7)))
        self.state = label(line, "Ready", size=13, bold=True)
        self.state.pack(side="left")
        self.skipped = label(line, color=self.c.warning, cursor="hand2", size=13, bold=True)
        self.skipped.pack(side="right")
        self.skipped.tip = "See which items were skipped and why."
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.skipped.bind(event, self.show_skipped)
        self.metrics = label(line, size=13, color=self.c.muted)
        self.metrics.pack(side="right", padx=px(12))
        self.context = label(line, size=13, color=self.c.muted, anchor="w")
        self.context.configure(text="Scanning won’t change or delete your files.")
        self.context.pack(side="left", fill="x", expand=True, padx=px(12))
        self.progress = ttk.Progressbar(self.view, mode="indeterminate")

    def _results_panel(self):
        panel = Panel(self.view)
        panel.pack(fill="both", expand=True, padx=px(24), pady=(px(16), 0))
        body = panel.body
        bar = tk.Frame(body, bg=self.c.panel)
        bar.pack(fill="x", padx=px(18))
        self.tabs = []
        for folders in (True, False):
            tab = tk.Frame(bar, bg=self.c.panel, cursor="hand2", takefocus=True)
            tab.pack(side="left", padx=(0, px(22)), fill="y")
            text = label(tab, bold=True, size=16)
            text.pack(pady=(px(19), px(16)))
            line = tk.Frame(tab, height=px(3))
            line.pack(side="bottom", fill="x")
            for widget in (tab, text, line):
                for event in ("<Button-1>", "<Return>", "<space>"):
                    widget.bind(event, lambda e, f=folders: self.switch(f))
            tab.bind("<FocusIn>", lambda e, t=text: t.configure(bg=self.c.hover))
            tab.bind("<FocusOut>", lambda e, t=text: t.configure(bg=self.c.panel))
            tab.tip = (
                "View large folders" if folders else "View individual files from the same scan"
            )
            self.tabs.append((text, line))
        self.search = Field(
            bar, self.query, width=242, icon="\ue721", hint="Filter by name or path"
        )
        self.search.pack(side="right", pady=px(11))
        self.check = tk.Checkbutton(
            bar,
            text="  Hide parent folders",
            image=self.images["unchecked"],
            selectimage=self.images["checked"],
            indicatoron=False,
            compound="left",
            font=face(14),
            bg=self.c.panel,
            fg=self.c.text,
            activeforeground=self.c.accent,
            activebackground=self.c.hover,
            selectcolor=self.c.panel,
            bd=0,
            relief="flat",
            highlightbackground=self.c.panel,
            highlightcolor=self.c.accent,
            highlightthickness=1,
            variable=self.deepest,
            command=self.reset_page,
            cursor="hand2",
        )
        self.check.tip = "If a folder and one of its subfolders both qualify, show only the subfolder. Clear to see both."
        self.search.tip = "Filter these results by name or full path (Ctrl + F)."
        self.check.pack(side="left", padx=px(4))
        self._footer(body)
        self._table(body)

    def _footer(self, body):
        bar = tk.Frame(body, bg=self.c.panel)
        bar.pack(side="bottom", fill="x", padx=px(15), pady=px(11))
        tk.Frame(body, bg=self.c.border, height=1).pack(side="bottom", fill="x")
        self.export_btn = Button(bar, "Export CSV", self.export, icon="\ue896")
        self.export_btn.pack(side="right")
        self.open_btn = Button(bar, "Open folder", self.reveal, width=166, icon="\ue8b7")
        self.open_btn.pack(side="right", padx=px(8))
        self.copy_btn = Button(bar, "Copy path", self.copy, icon="\ue8c8")
        self.copy_btn.pack(side="right")
        self.export_btn.tip = "Save all filtered results on every page as a CSV spreadsheet."
        self.copy_btn.tip = "Select a result to copy its full path (Ctrl + C)."
        self.count = label(bar, color=self.c.muted, size=13)
        self.count.pack(side="left", padx=(px(4), px(6)))
        self.prev = Button(bar, "", lambda: self.turn(-1), icon="\ue76b", width=32, height=32)
        self.next = Button(bar, "", lambda: self.turn(1), icon="\ue76c", width=32, height=32)
        self.prev.tip = "Previous page"
        self.next.tip = "Next page"

    def _table(self, body):
        self.container = tk.Frame(body, bg=self.c.panel)
        self.container.pack(fill="both", expand=True)
        self.tree = ResultTable(self.container, self.images, self.order, self.prefs.large_results)
        self.row_menu = tk.Menu(self.tree, tearoff=False, font=face())
        self.row_menu.add_command(label="Show in Explorer", command=self.reveal)
        self.row_menu.add_command(label="Copy path", command=self.copy)
        self.scroll = ttk.Scrollbar(self.container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = tk.Frame(self.container, bg=self.c.panel)
        self.illustration = label(
            self.empty, image=self.images["ready_dark" if self.prefs.dark else "ready"]
        )
        self.empty_title = label(self.empty, size=20, bold=True)
        self.empty_title.pack(pady=(px(6), px(4)))
        self.empty_detail = label(self.empty, color=self.c.muted, wraplength=px(620))
        self.empty_detail.pack()
        self.container.bind("<Configure>", self.position_empty)

    def _bindings(self):
        self.tree.bind("<<TreeviewSelect>>", self.selection_changed)
        self.tree.bind("<Double-1>", self.double_click)
        self.tree.bind("<Return>", self.reveal)
        self.tree.bind("<Control-c>", self.copy)
        self.tree.bind("<Button-3>", self.menu)

    def close(self):
        if self.running:
            self.cancel.set()
        self.tips.hide()
        for job in (self.notice_job, self.filter_job, getattr(self, "poll_job", None)):
            if job:
                self.root.after_cancel(job)
        self.root.destroy()

    def browse(self, event=None):
        self.close_settings()
        if not self.running:
            path = filedialog.askdirectory(
                parent=self.root, mustexist=True, title="Choose a folder to scan"
            )
            if path:
                self.choose_path(path)

    def choose_path(self, path):
        if not self.running:
            self.location.set(os.path.normpath(path))
            self.source.entry.xview_moveto(1)
            self.action.focus_set()

    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.running:
            return
        try:
            path = normalize_path(self.location.get())
            unit = self.unit.get()
            limit = threshold_bytes(self.amount.get(), unit)
        except ValueError as exc:
            messagebox.showwarning("Check scan settings", str(exc), parent=self.root)
            return
        self.location.set(path)
        self.source.entry.xview_moveto(1)
        self.inputs_at_scan = self.inputs()
        if self.prefs.remember_size:
            self.prefs.remember(self.amount.get(), unit)
            self.save_preferences()
        self.scope = f"{path}   •   > {self.amount.get()} {unit}"
        self.stats = None
        self.failure = ""
        self.results = Results()
        self.page = 0
        self.messages = queue.SimpleQueue()
        self.cancel = threading.Event()
        self._set_running(True)
        self.last_draw = time.monotonic()
        self.dirty = False
        self.update_status()
        self.refresh()
        threading.Thread(
            target=run_worker, args=(path, limit, self.cancel, self.messages), daemon=True
        ).start()
        self.poll_job = self.root.after(70, self.poll)

    def stop(self):
        self.cancel.set()
        self.action.text = "Stopping…"
        self.action.enable(False)
        self.update_status()

    def _set_running(self, active):
        self.running = active
        for widget in (self.source, self.browse_btn, self.number, self.units, *self.shortcuts):
            widget.enable(not active)
        self.action.text = "Stop scan" if active else "Start scan"
        self.action.kind = "stop" if active else "primary"
        self.action.icon = "\ue71a" if active else "\ue768"
        self.action.tip = (
            "Stop and keep partial results (Esc)."
            if active
            else "Scan this location for large files and folders."
        )
        self.action.enable(True)
        if active:
            self.progress.place(
                relx=0.5, y=px(233), anchor="center", relwidth=1, width=-px(56), height=px(3)
            )
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.place_forget()

    def poll(self):
        try:
            while True:
                message = self.messages.get_nowait()
                if message is None:
                    self._set_running(False)
                    self.update_status()
                    self.refresh()
                    return
                if isinstance(message, Exception):
                    self.failure = getattr(message, "strerror", None) or str(message)
                else:
                    self.stats, batch = message
                    self.results.extend(batch)
                    self.dirty |= bool(batch)
        except queue.Empty:
            pass
        self.update_status()
        if self.dirty and time.monotonic() - self.last_draw >= 0.75:
            self.refresh()
            self.last_draw = time.monotonic()
            self.dirty = False
        self.poll_job = self.root.after(100, self.poll)

    def update_status(self):
        stats = self.stats
        state, color = "Complete", self.c.success
        if self.running:
            state, color = ("Stopping…" if self.cancel.is_set() else "Scanning…"), self.c.accent
        elif self.failure:
            state, color = "Scan failed", self.c.error
        elif stats and stats.stopped:
            state, color = "Stopped • partial results", self.c.warning
        elif stats and stats.errors:
            state, color = "Complete with skips", self.c.warning
        if not self.running and self.inputs_at_scan != self.inputs():
            state, color = "Start scan to update results", self.c.warning
        self.dot.configure(fg=color)
        self.state.configure(text=state)
        self.context.configure(text=stats.path if stats and self.running else self.scope)
        self.metrics.configure(
            text=(
                f"{stats.files:,} files   •   {stats.folders:,} folders   •   "
                f"{format_size(stats.size)}   •   {stats.elapsed:.1f} s"
            )
            if stats
            else ""
        )
        skips = stats.errors + stats.links if stats else 0
        self.skipped.configure(
            text=f"{skips:,} skipped · View details" if skips else "", takefocus=bool(skips)
        )

    def switch(self, folders):
        self.folders = folders
        self.reset_page()

    def queue_filter(self, *args):
        if self.filter_job is not None:
            self.root.after_cancel(self.filter_job)
        self.filter_job = self.root.after(150, self.apply_filter)

    def apply_filter(self):
        self.filter_job = None
        self.reset_page()

    def reset_page(self):
        self.page = 0
        self.refresh()

    def order(self, column):
        self.descending = not self.descending if column == self.column else column == "Size"
        self.column = column
        self.reset_page()

    def turn(self, step):
        self.page += step
        self.render_page()

    def refresh(self):
        deepest = self.deepest.get()
        total = len(self.results.deepest if deepest else self.results.folders)
        for i, (name, count) in enumerate([("Folders", total), ("Files", len(self.results.files))]):
            text, line = self.tabs[i]
            active = (i == 0) == self.folders
            text.configure(
                text=f"{name}  {count:,}" if self.inputs_at_scan or count else name,
                fg=self.c.accent if active else self.c.muted,
            )
            line.configure(bg=self.c.accent if active else self.c.panel)
        if self.folders:
            self.check.pack(side="left", padx=px(4))
        else:
            self.check.pack_forget()
        self.open_btn.text = "Open folder" if self.folders else "Show in Explorer"
        self.open_btn.tip = (
            "Open the selected folder in Explorer."
            if self.folders
            else "Select the file in Explorer without opening it."
        )
        self.row_menu.entryconfigure(0, label=self.open_btn.text)
        self.tree.sort_indicator(self.column, self.descending)
        self.rows = self.results.select(
            self.folders, deepest, self.query.get(), self.column, self.descending
        )
        self.render_page()

    def render_page(self):
        n = len(self.rows)
        self.page = min(self.page, max(0, (n - 1) // PAGE_SIZE))
        first = self.page * PAGE_SIZE
        end = min(first + PAGE_SIZE, n)
        self.tree.display(self.rows[first:end])
        if n:
            self.empty.place_forget()
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()
            self.show_empty()
        self.export_btn.enable(n > 0)
        self.selection_changed()
        self.update_count()
        for button, enabled in ((self.prev, first > 0), (self.next, end < n)):
            if n > PAGE_SIZE:
                button.pack(side="left", padx=px(2))
                button.enable(enabled)
            else:
                button.pack_forget()

    def position_empty(self, event=None):
        if self.container.winfo_height() < px(255):
            self.illustration.pack_forget()
        else:
            self.illustration.pack(before=self.empty_title, pady=(0, px(2)))

    def show_empty(self):
        kind = "folders" if self.folders else "files"
        if self.failure:
            title, detail = (
                "Couldn’t scan this location",
                self.failure.rstrip(".") + ". Choose another drive or folder and try again.",
            )
        elif self.running:
            title, detail = "Scanning…", "Matches will appear here as the scan progresses."
        elif not self.stats:
            amount = self.amount.get().strip()
            title = "Ready to scan"
            detail = f"Click Start scan to find files and folders larger than {amount} {self.unit.get()}."
            if self.query.get().strip():
                detail = "Your filter will apply to the results when you start a scan."
            try:
                threshold_bytes(amount, self.unit.get())
            except ValueError:
                title, detail = "Enter a size limit", "Use a positive number, such as 10 or 0.5."
            if not self.location.get().strip():
                title, detail = (
                    "Choose a location",
                    "Select a drive, choose a folder or paste its path.",
                )
        elif self.query.get().strip():
            title, detail = "No matching " + kind, "Try a different name or clear the filter."
        elif self.stats.stopped:
            title, detail = (
                "Scan stopped",
                "No matching " + kind + " were found before you stopped the scan.",
            )
        else:
            title, detail = (
                "No " + kind + " above the limit",
                "Try a smaller size or choose a different location.",
            )
        self.empty_title.configure(text=title)
        self.empty_detail.configure(text=detail)
        self.position_empty()
        self.empty.place(relx=0.5, rely=0.5, y=px(18), anchor="center")

    def selection_changed(self, event=None):
        item = self.tree.selected()
        self.open_btn.icon = self.images["folder"] if item else "\ue8b7"
        self.copy_btn.enable(item is not None)
        self.open_btn.enable(item is not None)

    def copy(self, event=None):
        item = self.tree.selected()
        if item:
            self.root.clipboard_clear()
            self.root.clipboard_append(item.path)
            self.notice("Path copied")
        return "break"

    def update_count(self):
        n = len(self.rows)
        first = self.page * PAGE_SIZE
        end = min(first + PAGE_SIZE, n)
        self.count.configure(
            text=f"{first + 1:,}–{end:,} of {n:,}"
            if n > PAGE_SIZE
            else f"{n:,} result{'s' if n != 1 else ''}"
        )

    def notice(self, text):
        if self.notice_job:
            self.root.after_cancel(self.notice_job)
        self.count.configure(text=text)
        self.notice_job = self.root.after(1800, self.update_count)

    def reveal(self, event=None):
        item = self.tree.selected()
        if item:
            try:
                if item.is_folder:
                    os.startfile(item.path, "explore")
                else:
                    explorer = os.path.join(os.environ["SYSTEMROOT"], "explorer.exe")
                    subprocess.Popen([explorer, "/select,", item.path])
            except OSError as exc:
                messagebox.showerror("Couldn’t show this location", str(exc), parent=self.root)
        return "break"

    def double_click(self, event):
        if self.tree.identify_row(event.y):
            self.reveal()

    def menu(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            self.row_menu.tk_popup(event.x_root, event.y_root)

    def export(self):
        if self.filter_job:
            self.root.after_cancel(self.filter_job)
            self.apply_filter()
        rows = self.rows
        if not rows:
            return
        kind = "folders" if self.folders else "files"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export filtered results",
            initialfile=f"large_{kind}.csv",
            defaultextension=".csv",
            filetypes=[("CSV file", "*.csv")],
        )
        if path:
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                    write_csv(stream, rows)
                self.notice(f"Exported {len(rows):,}")
            except OSError as exc:
                messagebox.showerror("Couldn’t save CSV", str(exc), parent=self.root)

    def show_skipped(self, event=None):
        if self.stats:
            s = self.stats
            lines = [
                f"{s.links:,} links or junctions were skipped to avoid scanning a location twice.",
                f"{s.errors:,} items could not be read. Folder sizes include readable files only.",
            ]
            if s.examples:
                lines += [f"First {len(s.examples)} read errors"] + list(s.examples)
            self.details("Skipped items", "\n\n".join(lines))

    def details(self, title, content):
        dialog = tk.Toplevel(self.root, bg=self.c.panel)
        dialog.title(title)
        title_bar(dialog, self.prefs.dark)
        dialog.transient(self.root)
        dialog.geometry(f"{px(570)}x{px(485)}")
        dialog.bind("<Escape>", lambda e: dialog.destroy())
        label(dialog, title, size=20, bold=True).pack(anchor="w", padx=px(20), pady=px(14))
        Button(dialog, "Close", dialog.destroy).pack(
            side="bottom", anchor="e", padx=px(20), pady=px(12)
        )
        area = tk.Text(
            dialog,
            bg=self.c.panel,
            fg=self.c.text,
            wrap="word",
            selectbackground=self.c.selected,
            selectforeground=self.c.text,
            relief="flat",
            font=face(),
            padx=px(20),
            spacing2=px(2),
        )
        scroll = ttk.Scrollbar(dialog, command=area.yview)
        scroll.pack(side="right", fill="y")
        area.configure(yscrollcommand=scroll.set)
        area.insert("1.0", content)
        area.configure(state="disabled")
        area.pack(expand=True, fill="both")
        dialog.focus_set()


def launch():
    ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    Window(root)
    root.mainloop()
