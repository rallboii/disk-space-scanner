"""Small Tk controls shared by the Windows scanner window."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import font

ASSETS = Path(__file__).with_name("assets")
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


def label(parent, text="", *, size=14, bold=False, color=None, **options):
    return tk.Label(
        parent,
        text=text,
        font=face(size, bold),
        fg=color or parent._root().palette.text,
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
    def __init__(self, parent, *, radius=12, border=None, field=False, **kwargs):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, **kwargs)
        self.radius = radius
        self.c = self._root().palette
        self.fill = self.c.field if field else self.c.panel
        self.border = border or self.c.border
        self.body = tk.Frame(self, bg=self.fill)
        self.body.place(x=px(3), y=px(3), relwidth=1, relheight=1, width=-px(6), height=-px(6))
        self.bind("<Configure>", self.paint)

    def paint(self, event=None):
        self.delete("all")
        _rounded(self, self.fill, self.border, self.radius)


class Button(tk.Canvas):
    """A keyboard-focusable action with optional icon and an explicit disabled state."""

    def __init__(
        self, parent, text, command, *, icon="", kind="normal", width=None, height=36, tip=""
    ):
        self.tip = tip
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
        c = self._root().palette
        over = self.enabled and self.hover
        fill, edge, fg = {
            "normal": (c.hover if over else c.panel, c.outline, c.text),
            "quiet": (c.hover if over else self["bg"], "", c.text if over else c.muted),
            "link": (c.hover if over else self["bg"], "", c.accent),
            "primary": (c.primary_hover if over else c.primary, "", "#ffffff"),
            "stop": ("#a82b36" if over else "#c03541", "", "#ffffff"),
        }[self.kind]
        if not self.enabled:
            fill, edge, fg = c.stripe, c.border, c.disabled
        if self.focus_get() == self and self.enabled:
            edge = c.text if self.kind in ("primary", "stop") else c.accent
        _rounded(self, fill, edge, 8)
        x, y = self.winfo_width() / 2, self.winfo_height() / 2
        if self.icon:
            offset = (self.font.measure(self.text) + px(8)) / 2 if self.text else 0
            if isinstance(self.icon, tk.PhotoImage):
                self.create_image(x - offset, y, image=self.icon)
            else:
                self.create_text(x - offset, y, text=self.icon, font=glyph(15), fill=fg)
            x += px(12)
        self.create_text(x, y, text=self.text, font=self.font, fill=fg)


class Field(Panel):
    """Editable text or a read-only choice, optionally with a drop-down menu."""

    def __init__(self, parent, value, *, width=100, icon="", choices=None, readonly=False, hint=""):
        super().__init__(
            parent,
            radius=8,
            field=True,
            border=parent._root().palette.outline,
            width=px(width),
            height=px(40),
        )
        self.choices = choices
        self.value = value
        self.readonly = readonly
        self.enabled = True
        if icon:
            symbol = tk.Label(self.body, text=icon, font=glyph(), fg=self.c.muted, bg=self.fill)
            symbol.pack(side="left", padx=(px(7), px(4)))
        if choices:
            self.menu = tk.Menu(self, tearoff=False, font=face())
            arrow = tk.Label(
                self.body,
                text="\ue70d",
                font=glyph(12),
                bg=self.fill,
                fg=self.c.muted,
                cursor="hand2",
            )
            arrow.pack(side="right", fill="y", ipadx=px(8))
            arrow.tip = "Choose a size unit" if readonly else "Choose a drive (Alt + Down)"
            arrow.bind("<Button-1>", self.popup)
        self.entry = tk.Entry(
            self.body,
            textvariable=value,
            width=1,
            font=face(15),
            relief="flat",
            highlightthickness=0,
            fg=self.c.text,
            bg=self.fill,
            insertbackground=self.c.accent,
            selectbackground=self.c.selected,
            selectforeground=self.c.text,
            readonlybackground=self.fill,
            disabledbackground=self.fill,
            disabledforeground=self.c.disabled,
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
            self.hint = label(self.body, hint, color=self.c.muted, cursor="xterm")
            self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())
            self.clear_button = tk.Label(
                self.body,
                text="\ue711",
                font=glyph(13),
                bg=self.fill,
                fg=self.c.muted,
                cursor="hand2",
            )
            self.clear_button.tip = "Clear filter (Esc)"
            self.clear_button.bind("<Button-1>", self.clear)
            trace = value.trace_add("write", self.focus_changed)
            self.bind("<Destroy>", lambda e: value.trace_remove("write", trace))
            self.entry.bind("<Escape>", lambda e: self.clear() if self.value.get() else None)
            self.focus_changed()

    def clear(self, event=None):
        self.value.set("")
        self.entry.focus_set()
        return "break"

    def select_all(self, event=None):
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        return "break"

    def focus_changed(self, *args):
        focused = self.focus_get() == self.entry
        self.border = self.c.accent if focused else self.c.outline
        self.paint()
        if hasattr(self, "hint"):
            if self.value.get():
                self.clear_button.pack(side="right", fill="y", ipadx=px(7), before=self.entry)
            else:
                self.clear_button.pack_forget()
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


class HoverTips:
    """One delayed tip per window. Child controls inherit the tip on their parent."""

    def __init__(self, root, enabled):
        self.root = root
        self.enabled = enabled
        self.job = None
        self.bubble = None
        self.text = ""
        root.bind("<Motion>", self.move, add=True)
        for event in ("<ButtonPress>", "<KeyPress>", "<MouseWheel>", "<FocusOut>"):
            root.bind(event, self.hide, add=True)
        root.bind("<Leave>", lambda e: self.hide() if e.widget is root else None, add=True)

    def move(self, event):
        if not self.enabled():
            return
        target = event.widget
        while target and not hasattr(target, "tip"):
            target = getattr(target, "master", None)
        text = getattr(target, "tip", "")
        if callable(text):
            text = text(event)
        if text == self.text:
            return
        self.hide()
        if text:
            self.text = text
            self.job = self.root.after(500, self.show)

    def show(self):
        self.job = None
        if not self.enabled() or not self.text:
            return
        root = self.root
        c = root.palette
        self.bubble = tk.Label(
            root,
            text=self.text,
            font=face(13),
            fg=c.text,
            bg=c.heading,
            padx=px(11),
            pady=px(7),
            wraplength=px(380),
            justify="left",
            highlightthickness=1,
            highlightbackground=c.outline,
        )
        x = root.winfo_pointerx() - root.winfo_rootx()
        y = root.winfo_pointery() - root.winfo_rooty()
        x = max(4, min(x, root.winfo_width() - self.bubble.winfo_reqwidth() - 4))
        h = self.bubble.winfo_reqheight()
        y = y + px(20) if y + h + px(25) < root.winfo_height() else max(4, y - h - px(12))
        self.bubble.place(x=x, y=y)
        self.bubble.lift()

    def hide(self, event=None):
        if self.job:
            self.root.after_cancel(self.job)
        if self.bubble:
            self.bubble.destroy()
        self.job = self.bubble = None
        self.text = ""
