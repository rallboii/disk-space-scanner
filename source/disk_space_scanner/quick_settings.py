"""Keyboard and pointer controls for live preferences."""

import tkinter as tk

from disk_space_scanner.widgets import Button, Panel, face, label, px

OPTIONS = (
    ("dark", "Dark mode", "Switch between dark and light backgrounds."),
    ("large_results", "Larger result text", "Enlarge names, sizes and folder paths."),
    ("remember_size", "Remember size limit", "Reuse the size limit next time you open the app."),
    ("tips", "Hover tips", "Point to a control or result for more detail."),
)


class QuickSettings(Panel):
    def __init__(self, parent, preferences, change, close):
        super().__init__(parent, width=px(436), height=px(384), border=parent.palette.outline)
        self.prefs = preferences
        self.change = change
        self.rows = {}
        label(self.body, "Quick settings", size=19, bold=True).pack(
            anchor="w", padx=px(19), pady=(px(15), px(9))
        )
        self.x = Button(
            self.body,
            "",
            close,
            kind="quiet",
            width=32,
            height=32,
            icon="\ue711",
            tip="Close settings (Esc)",
        )
        self.x.place(relx=1, x=-px(12), y=px(10), anchor="ne")
        for key, title, note in OPTIONS:
            row = tk.Canvas(
                self.body,
                bg=self.c.panel,
                height=px(61),
                bd=0,
                highlightthickness=0,
                cursor="hand2",
                takefocus=True,
            )
            row.pack(fill="x", padx=px(10))
            self.rows[key] = row
            row.create_text(
                px(9), px(18), text=title, font=face(15, True), anchor="w", fill=self.c.text
            )
            row.create_text(px(9), px(40), text=note, font=face(13), anchor="w", fill=self.c.muted)
            for event in ("<Button-1>", "<space>", "<Return>"):
                row.bind(event, lambda e, name=key: self.change(name))
            for event in ("<Configure>", "<FocusIn>", "<FocusOut>", "<Enter>", "<Leave>"):
                row.bind(event, lambda e, name=key: self.paint_switch(name))
        tk.Frame(self.body, bg=self.c.border, height=1).pack(fill="x", padx=px(18), pady=px(7))
        footer = tk.Frame(self.body, bg=self.c.panel)
        footer.pack(fill="x", padx=px(14), pady=px(7))
        self.reset = Button(footer, "Restore defaults", lambda: change("reset"), kind="quiet")
        self.reset.pack(side="left")
        self.done = Button(footer, "Done", close, kind="primary", width=92)
        self.done.pack(side="right")
        self.controls = [self.x, *self.rows.values(), self.reset, self.done]
        for widget in self.controls:
            widget.bind("<Tab>", lambda e: self.cycle(e.widget, 1))
            widget.bind("<Shift-Tab>", lambda e: self.cycle(e.widget, -1))
        self.place(relx=1, x=-px(24), y=px(66), anchor="ne")
        tk.Misc.lift(self)

    def cycle(self, widget, offset):
        i = (self.controls.index(widget) + offset) % len(self.controls)
        self.controls[i].focus_set()
        return "break"

    def paint_switch(self, key):
        row = self.rows[key]
        active = getattr(self.prefs, key)
        pointer = row.winfo_containing(*row.winfo_pointerxy())
        row.configure(bg=self.c.hover if pointer == row or row.focus_get() == row else self.c.panel)
        row.delete("toggle")
        y = px(30)
        x = row.winfo_width() - px(32)
        d = px(10)
        row.create_text(
            x - px(32),
            y,
            text="On" if active else "Off",
            anchor="e",
            font=face(13, True),
            fill=self.c.accent if active else self.c.muted,
            tags="toggle",
        )
        color = self.c.primary if active else self.c.outline
        row.create_line(
            x - d, y, x + d, y, width=px(23), capstyle="round", fill=color, tags="toggle"
        )
        knob = x + d if active else x - d
        r = px(8)
        row.create_oval(knob - r, y - r, knob + r, y + r, fill="#ffffff", outline="", tags="toggle")
