"""Shared colors for the application, including native Windows title bars."""

import ctypes
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    background: str
    panel: str
    field: str
    stripe: str
    border: str
    outline: str
    text: str
    muted: str
    disabled: str
    accent: str
    hover: str
    selected: str
    heading: str
    success: str
    warning: str
    error: str
    primary: str = "#2963df"
    primary_hover: str = "#1c52c8"


DARK = Palette(
    background="#0f131c",
    panel="#191f2c",
    field="#111722",
    stripe="#1e2635",
    border="#2d384c",
    outline="#45546c",
    text="#f2f5fc",
    muted="#b2bfd4",
    disabled="#8998af",
    accent="#8ab6ff",
    hover="#293954",
    selected="#244679",
    heading="#232d3f",
    success="#59d7b1",
    warning="#ffcb80",
    error="#ff8d97",
)
LIGHT = Palette(
    background="#f3f6fb",
    panel="#ffffff",
    field="#ffffff",
    stripe="#f6f8fc",
    border="#dbe3ee",
    outline="#bcc9dd",
    text="#16253f",
    muted="#53657e",
    disabled="#6b7890",
    accent="#2057cb",
    hover="#eaf1ff",
    selected="#dceaff",
    heading="#f0f4fa",
    success="#137960",
    warning="#925308",
    error="#bf3541",
)


def title_bar(window, dark: bool):
    """Use a matching frame on versions of Windows that support dark captions."""
    if os.name != "nt":
        return

    def apply_caption():
        # Tk creates its native frame when mapping the window. Windows 11 can
        # also color the caption and its text independently of system colors.
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        colors = DARK if dark else LIGHT
        for attribute, color in ((20, int(dark)), (35, colors.background), (36, colors.text)):
            if isinstance(color, str):
                color = int.from_bytes(bytes.fromhex(color[1:]), "little")
            value = ctypes.c_uint(color)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )

    def on_map(event):
        if event.widget is window:
            window.unbind("<Map>", binding)
            apply_caption()

    if window.winfo_ismapped():
        apply_caption()
    else:
        binding = window.bind("<Map>", on_map, add=True)
