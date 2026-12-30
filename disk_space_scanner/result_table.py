"""Paged, sortable result table with stable selection across scan updates."""

from __future__ import annotations

import os
from tkinter import font, ttk

from disk_space_scanner.scanner import Match, format_size
from disk_space_scanner.widgets import FAINT, INK, MUTED, WHITE, face, px

COLUMNS = {"Name": "#0", "Size": "Size", "Location": "Location"}


class ResultTable(ttk.Treeview):
    def __init__(self, parent, images, on_sort):
        super().__init__(parent, columns=("Size", "Location"), selectmode="browse", height=2)
        self.images = images
        self.visible: dict[str, Match] = {}
        self.widths = None
        self._style()
        self.column("#0", width=px(230), minwidth=px(100))
        self.column("Size", width=px(145), minwidth=px(110), stretch=False)
        self.column("Location", width=px(470), minwidth=px(135))
        self.tag_configure("stripe", background=FAINT)

        for title, column in COLUMNS.items():
            self.heading(column, anchor="w", command=lambda c=title: on_sort(c))
        self.bind("<Configure>", self.fit_columns)
        self.bind("<ButtonRelease-1>", self.fit_columns)

    def _style(self):
        style = ttk.Style()
        style.theme_use("clam")
        self.row_font = font.Font(font=face())
        style.configure(
            "Treeview",
            rowheight=px(37),
            font=self.row_font,
            foreground=INK,
            background=WHITE,
            fieldbackground=WHITE,
            borderwidth=0,
            relief="flat",
            indent=px(6),
        )
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.map(
            "Treeview", background=[("selected", "#dceaff")], foreground=[("selected", "#10489e")]
        )
        style.configure(
            "Treeview.Heading",
            font=face(13, True),
            foreground=MUTED,
            background="#f0f4fa",
            borderwidth=0,
            relief="flat",
            padding=(px(12), px(9)),
        )
        style.map("Treeview.Heading", background=[("active", "#e7edf7")])
        style.configure(
            "Vertical.TScrollbar",
            arrowsize=px(12),
            troughcolor=WHITE,
            background="#d7e0ef",
            borderwidth=0,
            arrowcolor=MUTED,
        )

    def sort_indicator(self, order, descending):
        for title, column in COLUMNS.items():
            arrow = ("  ↓" if descending else "  ↑") if title == order else ""
            self.heading(column, text=title + arrow)

    def selected(self):
        keys = self.selection()
        return self.visible.get(keys[0]) if keys else None

    def display(self, items: list[Match]):
        selection = self.selection()
        offset = self.yview()[0]
        self.delete(*self.get_children())
        self.visible.clear()
        for i, item in enumerate(items):
            key = str(id(item))
            self.visible[key] = item
            self.insert(
                "",
                "end",
                iid=key,
                image=self.images["folder" if item.is_folder else "file"],
                values=("   " + format_size(item.size), ""),
                tags=("stripe",) if i % 2 else (),
            )
        if selection and selection[0] in self.visible:
            self.selection_set(selection[0])
            self.focus(selection[0])
            self.yview_moveto(offset)
        else:
            self.yview_moveto(0)
        self.fit_columns()

    def fit_columns(self, event=None):
        widths = (self.column("#0", "width") - px(58), self.column("Location", "width") - px(24))
        if event and widths == self.widths:
            return
        self.widths = widths
        locations = {}
        for key, item in self.visible.items():
            path = os.path.dirname(item.path)
            if path not in locations:
                locations[path] = self._compact(path, widths[1], 3)
            self.set(key, "Location", "   " + locations[path])
            self.item(key, text="  " + self._compact(item.name, widths[0], 6))

    def _compact(self, text, width, keep):
        """Show both ends of a long path, keeping the extension visible."""
        if self.row_font.measure(text) <= width:
            return text
        prefix = text[:keep] + "…"
        low, high = 0, len(text) - keep
        while low < high:
            mid = (low + high + 1) // 2
            if self.row_font.measure(prefix + text[-mid:]) <= width:
                low = mid
            else:
                high = mid - 1
        return prefix + text[len(text) - low :]
