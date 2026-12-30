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

from disk_space_scanner.result_table import ResultTable
from disk_space_scanner.results import Results, write_csv
from disk_space_scanner.scanner import (
    DEFAULT_GB,
    UNITS,
    Match,
    Progress,
    format_size,
    normalize_path,
    scan,
    threshold_bytes,
)
from disk_space_scanner.widgets import (
    ASSETS,
    BG,
    BLUE,
    BORDER,
    GREEN,
    INK,
    MUTED,
    RED,
    WHITE,
    Button,
    Field,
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

Deepest folders only
If a folder and one of its subfolders both qualify, only the subfolder appears. Clear the checkbox to see every qualifying folder. Parent sizes include child sizes.

Files and folders
Both views use the same scan. Filter by any part of a name or path. Select a heading to sort. Export CSV saves all filtered rows across all pages in the current view.

Sizes and access
Sizes are logical file lengths (1 GB = 1,024 MB). Shared hard links can count more than once. Compressed or cloud files can use less space on disk. Links and junctions inside the scan are skipped. Click the skipped count for details.

Shortcuts
Ctrl+O   Browse       Ctrl+F   Filter       Ctrl+C   Copy selected path
Enter or double-click   Show in Explorer       Esc   Stop scan"""


def drives():
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return [f"{chr(65 + i)}:\\" for i in range(26) if mask & (1 << i)]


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
    def __init__(self, root: tk.Tk):
        self.root = root
        configure_scale(root)
        root.title(TITLE)
        root.iconbitmap(str(ASSETS / "scanner.ico"))
        root.configure(bg=BG)
        root.geometry(
            f"{min(px(1080), root.winfo_screenwidth() - px(50))}x{min(px(734), root.winfo_screenheight() - px(100))}"
        )
        root.minsize(px(840), px(530))
        self.images = {
            key: picture(key, width)
            for key, width in [("logo", 40), ("ready", 108), ("folder", 18), ("file", 18)]
        }
        self.location = tk.StringVar(value=os.environ.get("SYSTEMDRIVE", "C:") + "\\")
        self.amount = tk.StringVar(value=DEFAULT_GB)
        self.unit = tk.StringVar(value="GB")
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
        self._header()
        self._controls()
        self._status()
        self._results_panel()
        self._bindings()
        self.refresh()

    def _header(self):
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=px(26), pady=(px(20), px(17)))
        label(bar, image=self.images["logo"]).pack(side="left")
        label(bar, TITLE, size=24, bold=True).pack(side="left", padx=px(12))
        Button(
            bar,
            "How it works",
            lambda: self.details("How it works", HELP),
            icon="\ue897",
            kind="quiet",
        ).pack(side="right")

    def _controls(self):
        panel = Panel(self.root, height=px(106))
        panel.pack(fill="x", padx=px(24))
        body = panel.body
        body.columnconfigure(0, weight=1)
        label(body, "Scan location", bold=True).grid(
            row=0, column=0, sticky="w", padx=px(18), pady=(px(13), px(7))
        )
        label(body, "Larger than", bold=True).grid(
            row=0, column=2, columnspan=2, sticky="w", pady=(px(13), px(7))
        )
        self.source = Field(body, self.location, icon="\ue7b8", choices=drives)
        self.source.grid(row=1, column=0, sticky="ew", padx=(px(18), px(8)))
        self.browse_btn = Button(body, "Browse", self.browse, icon="\ue8b7", height=40)
        self.browse_btn.grid(row=1, column=1, padx=(0, px(24)))
        self.number = Field(body, self.amount, width=84)
        self.number.grid(row=1, column=2, padx=(0, px(6)))
        self.units = Field(body, self.unit, width=76, choices=lambda: UNITS, readonly=True)
        self.units.grid(row=1, column=3)
        self.action = Button(
            body, "Start scan", self.toggle, icon="\ue768", kind="primary", width=148, height=40
        )
        self.action.grid(row=1, column=4, padx=(px(24), px(18)))
        for control in (self.source, self.number):
            control.entry.bind("<Return>", lambda e: self.start())

    def _status(self):
        line = tk.Frame(self.root, bg=BG)
        line.pack(side="bottom", fill="x", padx=px(27), pady=px(12))
        self.dot = label(line, "●", color=GREEN, size=12)
        self.dot.pack(side="left", padx=(0, px(7)))
        self.state = label(line, "Ready", size=13, bold=True)
        self.state.pack(side="left")
        self.skipped = label(line, color="#9b5405", cursor="hand2", size=13, bold=True)
        self.skipped.pack(side="right")
        self.skipped.bind("<Button-1>", self.show_skipped)
        self.metrics = label(line, size=13, color=MUTED)
        self.metrics.pack(side="right", padx=px(12))
        self.context = label(line, size=13, color=MUTED, anchor="w")
        self.context.pack(side="left", fill="x", expand=True, padx=px(12))
        self.progress = ttk.Progressbar(self.root, mode="indeterminate")

    def _results_panel(self):
        panel = Panel(self.root)
        panel.pack(fill="both", expand=True, padx=px(24), pady=(px(16), 0))
        body = panel.body
        bar = tk.Frame(body, bg=WHITE)
        bar.pack(fill="x", padx=px(18))
        self.tabs = []
        for folders in (True, False):
            tab = tk.Frame(bar, bg=WHITE, cursor="hand2", takefocus=True)
            tab.pack(side="left", padx=(0, px(22)), fill="y")
            text = label(tab, bold=True, size=16)
            text.pack(pady=(px(19), px(16)))
            line = tk.Frame(tab, height=px(3))
            line.pack(side="bottom", fill="x")
            for widget in (tab, text, line):
                for event in ("<Button-1>", "<Return>", "<space>"):
                    widget.bind(event, lambda e, f=folders: self.switch(f))
            tab.bind("<FocusIn>", lambda e, t=text: t.configure(bg="#eaf1ff"))
            tab.bind("<FocusOut>", lambda e, t=text: t.configure(bg=WHITE))
            self.tabs.append((text, line))
        self.search = Field(
            bar, self.query, width=242, icon="\ue721", hint="Filter by name or path"
        )
        self.search.pack(side="right", pady=px(11))
        self.check = tk.Checkbutton(
            bar,
            text="Deepest folders only",
            variable=self.deepest,
            command=self.reset_page,
            bg=WHITE,
            activebackground=WHITE,
            fg=MUTED,
            selectcolor=WHITE,
            font=face(13),
            cursor="hand2",
            bd=0,
            highlightthickness=1,
            highlightbackground=WHITE,
            highlightcolor=BLUE,
        )
        self.check.pack(side="left", padx=px(4))
        self._footer(body)
        self._table(body)

    def _footer(self, body):
        bar = tk.Frame(body, bg=WHITE)
        bar.pack(side="bottom", fill="x", padx=px(15), pady=px(11))
        tk.Frame(body, bg=BORDER, height=1).pack(side="bottom", fill="x")
        self.export_btn = Button(bar, "Export CSV", self.export, icon="\ue896")
        self.export_btn.pack(side="right")
        self.open_btn = Button(bar, "Show in Explorer", self.reveal, icon="\ue8b7")
        self.open_btn.pack(side="right", padx=px(8))
        self.copy_btn = Button(bar, "Copy path", self.copy, icon="\ue8c8")
        self.copy_btn.pack(side="right")
        self.count = label(bar, color=MUTED, size=13)
        self.count.pack(side="left", padx=(px(4), px(6)))
        self.prev = Button(bar, "", lambda: self.turn(-1), icon="\ue76b", width=32, height=32)
        self.next = Button(bar, "", lambda: self.turn(1), icon="\ue76c", width=32, height=32)

    def _table(self, body):
        self.container = tk.Frame(body, bg=WHITE)
        self.container.pack(fill="both", expand=True)
        self.tree = ResultTable(self.container, self.images, self.order)
        self.row_menu = tk.Menu(self.tree, tearoff=False, font=face())
        self.row_menu.add_command(label="Show in Explorer", command=self.reveal)
        self.row_menu.add_command(label="Copy path", command=self.copy)
        self.scroll = ttk.Scrollbar(self.container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = tk.Frame(self.container, bg=WHITE)
        self.illustration = label(self.empty, image=self.images["ready"])
        self.empty_title = label(self.empty, size=20, bold=True)
        self.empty_title.pack(pady=(px(6), px(4)))
        self.empty_detail = label(self.empty, color=MUTED, wraplength=px(620))
        self.empty_detail.pack()
        self.container.bind("<Configure>", self.position_empty)

    def _bindings(self):
        self.query.trace_add("write", self.queue_filter)
        self.tree.bind("<<TreeviewSelect>>", self.selection_changed)
        self.tree.bind("<Double-1>", self.double_click)
        self.tree.bind("<Return>", self.reveal)
        self.tree.bind("<Control-c>", self.copy)
        self.tree.bind("<Button-3>", self.menu)
        self.root.bind("<Control-o>", self.browse)
        self.root.bind("<Control-f>", self.search.select_all)
        self.root.bind("<Escape>", lambda e: self.stop() if self.running else None)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        if self.running:
            self.cancel.set()
        self.root.destroy()

    def browse(self, event=None):
        if not self.running:
            path = filedialog.askdirectory(
                parent=self.root, mustexist=True, title="Choose a folder to scan"
            )
            if path:
                self.location.set(os.path.normpath(path))
                self.source.entry.xview_moveto(1)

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
        self.scope = f"{path}   •   > {self.amount.get()} {unit}"
        self.stats = None
        self.failure = ""
        self.results = Results()
        self.page = 0
        if self.query.get():
            self.query.set("")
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
        self.root.after(70, self.poll)

    def stop(self):
        self.cancel.set()
        self.action.text = "Stopping…"
        self.action.enable(False)
        self.update_status()

    def _set_running(self, active):
        self.running = active
        for widget in (self.source, self.browse_btn, self.number, self.units):
            widget.enable(not active)
        self.action.text = "Stop scan" if active else "Start scan"
        self.action.kind = "stop" if active else "primary"
        self.action.icon = "\ue71a" if active else "\ue768"
        self.action.enable(True)
        if active:
            self.progress.place(
                relx=0.5, y=px(191), anchor="center", relwidth=1, width=-px(56), height=px(3)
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
        self.root.after(100, self.poll)

    def update_status(self):
        stats = self.stats
        state, color = "Complete", GREEN
        if self.running:
            state, color = ("Stopping…" if self.cancel.is_set() else "Scanning…"), BLUE
        elif self.failure:
            state, color = "Scan failed", RED
        elif stats and stats.stopped:
            state, color = "Stopped • partial results", "#995922"
        elif stats and stats.errors:
            state, color = "Complete with skips", "#995922"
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
        self.skipped.configure(text=f"{skips:,} skipped" if skips else "")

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
            text.configure(text=f"{name}  {count:,}", fg=BLUE if active else MUTED)
            line.configure(bg=BLUE if active else WHITE)
        if self.folders:
            self.check.pack(side="left", padx=px(4))
        else:
            self.check.pack_forget()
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
        if self.container.winfo_height() < px(240):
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
        elif self.query.get().strip():
            title, detail = "No matching " + kind, "Try a different name or clear the filter."
        elif self.running:
            title, detail = "Scanning…", "Matches will appear here as the scan progresses."
        elif not self.stats:
            title, detail = (
                "Ready to scan",
                "Choose a drive or folder and a size limit, then select Start scan.",
            )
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
        dialog = tk.Toplevel(self.root, bg=WHITE)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.geometry(f"{px(570)}x{px(485)}")
        dialog.bind("<Escape>", lambda e: dialog.destroy())
        label(dialog, title, size=20, bold=True).pack(anchor="w", padx=px(20), pady=px(14))
        Button(dialog, "Close", dialog.destroy).pack(
            side="bottom", anchor="e", padx=px(20), pady=px(12)
        )
        area = tk.Text(
            dialog,
            bg=WHITE,
            fg=INK,
            wrap="word",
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
