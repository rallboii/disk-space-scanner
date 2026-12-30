"""Small Tk controls shared by the Windows scanner window."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import font

ASSETS = Path(__file__).with_name("assets")
BG = "#f3f6fb"
WHITE = "#ffffff"
INK = "#16253f"
MUTED = "#53657e"
BORDER = "#dbe3ee"
BLUE = "#235bdb"
FAINT = "#f6f8fc"
GREEN = "#137960"
RED = "#bf3541"
_SCALE = 1.0


def configure_scale(root: tk.Tk) -> None:
    global _SCALE
    _SCALE = root.winfo_fpixels("1i") / 96


def px(value: float) -> int:
    return round(value * _SCALE)


def face(size=14, bold=False):
    return ("Segoe UI Semibold" if bold else "Segoe UI", -px(size))


def glyph(size=16):
    return ("Segoe MDL2 Assets", -px(size))


def picture(name: str, width: int) -> tk.PhotoImage:
    source = tk.PhotoImage(file=ASSETS / (name + ".png"))
    return source.subsample(max(1, round(source.width() / px(width))))


def label(parent, text="", *, size=14, bold=False, color=INK, **options):
    return tk.Label(
        parent,
        text=text,
        font=face(size, bold),
        fg=color,
        bg=parent["bg"],
        bd=0,
        padx=0,
        pady=0,
        **options,
    )


def _rounded(canvas, fill, border, radius):
    w, h = canvas.winfo_width() - 1, canvas.winfo_height() - 1
    r = min(px(radius), w // 2, h // 2)
    canvas.create_polygon(
        r,
        0,
        w - r,
        0,
        w,
        0,
        w,
        r,
        w,
        h - r,
        w,
        h,
        w - r,
        h,
        r,
        h,
        0,
        h,
        0,
        h - r,
        0,
        r,
        0,
        0,
        smooth=True,
        fill=fill,
        outline=border,
        width=1,
    )


class Panel(tk.Canvas):
    def __init__(self, parent, *, radius=12, border=BORDER, **kwargs):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, **kwargs)
        self.radius = radius
        self.border = border
        self.body = tk.Frame(self, bg=WHITE)
        self.body.place(x=px(3), y=px(3), relwidth=1, relheight=1, width=-px(6), height=-px(6))
        self.bind("<Configure>", self.paint)

    def paint(self, event=None):
        self.delete("all")
        _rounded(self, WHITE, self.border, self.radius)


class Button(tk.Canvas):
    """A keyboard-focusable action with optional icon and an explicit disabled state."""

    def __init__(self, parent, text, command, *, icon="", kind="normal", width=None, height=36):
        self.text = text
        self.command = command
        self.icon = icon
        self.kind = kind
        self.enabled = True
        self.hover = False
        self.font = font.Font(font=face(14, True))
        auto = self.font.measure(text) + px(26 + (24 if icon else 0))
        super().__init__(
            parent,
            width=px(width) if width else auto,
            height=px(height),
            highlightthickness=0,
            bd=0,
            takefocus=True,
            bg=parent["bg"],
            cursor="hand2",
        )
        for event in ("<Configure>", "<FocusIn>", "<FocusOut>"):
            self.bind(event, self.paint)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<space>", self.invoke)
        self.bind("<Return>", self.invoke)
        self.pressed = False

    def _press(self, event):
        if self.enabled:
            self.focus_set()
            self.pressed = True

    def _release(self, event):
        pressed, self.pressed = self.pressed, False
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self, event=None):
        if self.enabled:
            self.command()
        return "break"

    def _hover(self, active):
        self.hover = active
        self.paint()

    def enable(self, enabled):
        self.enabled = bool(enabled)
        self.configure(takefocus=self.enabled, cursor="hand2" if self.enabled else "")
        self.paint()

    def paint(self, event=None):
        self.delete("all")
        over = self.enabled and self.hover
        fill, edge, fg = {
            "normal": ("#edf4ff" if over else WHITE, "#ced9e7", INK),
            "quiet": ("#e6edfa" if over else self["bg"], "", MUTED),
            "primary": ("#164ac1" if over else BLUE, "", WHITE),
            "stop": ("#a82b36" if over else RED, "", WHITE),
        }[self.kind]
        if not self.enabled:
            fill, edge, fg = FAINT, BORDER, "#8492a8"
        if self.focus_get() == self:
            edge = INK if self.kind in ("primary", "stop") else BLUE
        _rounded(self, fill, edge, 8)
        x, y = self.winfo_width() / 2, self.winfo_height() / 2
        if self.icon:
            offset = (self.font.measure(self.text) + px(8)) / 2 if self.text else 0
            self.create_text(x - offset, y, text=self.icon, font=glyph(15), fill=fg)
            x += px(12)
        self.create_text(x, y, text=self.text, font=self.font, fill=fg)


class Field(Panel):
    """Editable text or a read-only choice, optionally with a drop-down menu."""

    def __init__(self, parent, value, *, width=100, icon="", choices=None, readonly=False, hint=""):
        super().__init__(parent, radius=8, border="#ccd7e6", width=px(width), height=px(40))
        self.choices = choices
        self.value = value
        self.readonly = readonly
        self.enabled = True
        if icon:
            symbol = tk.Label(self.body, text=icon, font=glyph(), fg=MUTED, bg=WHITE)
            symbol.pack(side="left", padx=(px(7), px(4)))
        if choices:
            self.menu = tk.Menu(self, tearoff=False, font=face())
            arrow = tk.Label(
                self.body, text="\ue70d", font=glyph(12), bg=WHITE, fg=MUTED, cursor="hand2"
            )
            arrow.pack(side="right", fill="y", ipadx=px(8))
            arrow.bind("<Button-1>", self.popup)
        self.entry = tk.Entry(
            self.body,
            textvariable=value,
            width=1,
            font=face(15),
            relief="flat",
            highlightthickness=0,
            fg=INK,
            bg=WHITE,
            insertbackground=BLUE,
            readonlybackground=WHITE,
            disabledbackground=WHITE,
            disabledforeground=MUTED,
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(px(2 if icon else 8), px(4)))
        self.entry.bind("<FocusIn>", self.focus_changed)
        self.entry.bind("<FocusOut>", self.focus_changed)
        self.entry.bind("<Control-a>", self.select_all)
        if choices:
            self.entry.bind("<Alt-Down>", self.popup)
        if readonly:
            self.entry.configure(state="readonly", cursor="hand2")
            self.entry.bind("<Button-1>", self.popup)
            self.entry.bind("<space>", self.popup)
        if hint:
            self.hint = label(self.body, hint, color=MUTED, cursor="xterm")
            self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())
            value.trace_add("write", self.focus_changed)
            self.focus_changed()

    def select_all(self, event=None):
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        return "break"

    def focus_changed(self, *args):
        focused = self.focus_get() == self.entry
        self.border = BLUE if focused else "#ccd7e6"
        self.paint()
        if hasattr(self, "hint"):
            if focused or self.value.get():
                self.hint.place_forget()
            else:
                self.hint.place(in_=self.entry, x=1, rely=0.5, anchor="w")

    def enable(self, enabled):
        self.enabled = enabled
        self.entry.configure(
            state=("readonly" if self.readonly else "normal") if enabled else "disabled"
        )

    def popup(self, event=None):
        if self.enabled:
            self.entry.focus_set()
            # Windows dispatches the selected command after tk_popup returns.
            self.menu.delete(0, "end")
            for option in self.choices():
                self.menu.add_command(
                    label=f"  {option}      ", command=lambda s=option: self.value.set(s)
                )
            self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        return "break"
