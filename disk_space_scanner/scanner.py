"""Single-pass, read-only disk scan. No dependencies on the user interface."""

from __future__ import annotations

import os
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from threading import Event

UNITS = {"KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4}
DEFAULT_GB = "10"
MAX_EXAMPLES = 40


def threshold_bytes(value: str, unit: str) -> int:
    try:
        amount = Decimal(value.strip().replace(",", "."))
    except InvalidOperation:
        amount = Decimal("NaN")
    factor = Decimal(UNITS[unit])
    if not amount.is_finite() or not 1 / factor <= amount <= 2**63 / factor:
        raise ValueError("Enter a positive size of at least one byte, such as 0.5 GB.")
    return int(amount * factor)


def format_size(size: int) -> str:
    for unit, factor in reversed(UNITS.items()):
        if size >= factor:
            return f"{size / factor:,.2f} {unit}"
    return f"{size:,} B"


def normalize_path(value: str) -> str:
    path = value.strip().strip('"')
    if not path:
        raise ValueError("Choose a drive or enter a folder path.")
    if not os.path.isabs(path):
        path = os.path.expanduser(os.path.expandvars(path))
    if os.name == "nt":
        drive, tail = os.path.splitdrive(path)
        if drive and not tail:
            path += "\\"
        elif drive and not tail.startswith(("\\", "/")):
            raise ValueError(r"Use a full folder path, such as C:\Users.")
    return os.path.abspath(path)


def _long_path(path: str) -> str:
    if os.name != "nt" or path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


@dataclass(frozen=True, slots=True)
class Match:
    path: str
    size: int
    is_folder: bool
    deepest: bool = False

    @property
    def name(self) -> str:
        return os.path.basename(self.path) or self.path


@dataclass(frozen=True, slots=True)
class Progress:
    path: str
    files: int
    folders: int
    size: int
    links: int
    errors: int
    examples: tuple[str, ...]
    elapsed: float
    stopped: bool = False


@dataclass(slots=True)
class _Folder:
    path: str
    entries: Iterator[os.DirEntry]
    size: int = 0
    large_child: bool = False


@dataclass
class _Counts:
    files: int = 0
    folders: int = 0
    size: int = 0
    links: int = 0
    errors: int = 0
    examples: list[str] = field(default_factory=list)

    def skip(self, path: str, exc: OSError) -> None:
        self.errors += 1
        if len(self.examples) < MAX_EXAMPLES:
            self.examples.append(f"{path}  —  {exc.strerror or str(exc)}")


def scan(
    root: str,
    limit: int,
    on_match: Callable[[Match], None],
    cancel: Event | None = None,
    on_progress: Callable[[Progress], None] | None = None,
) -> Progress:
    """Emit files immediately and folders after their last child finishes.

    Hold only the active branch open. A qualifying descendant implies its
    direct ancestor also exceeds the limit, so one flag per folder suffices.
    A stopped scan never publishes unfinished folder totals.
    """
    root = normalize_path(root)
    cancel = cancel or Event()
    started = time.monotonic()
    counts = _Counts()

    def snapshot(path: str, stopped: bool = False) -> Progress:
        return Progress(
            path,
            counts.files,
            counts.folders,
            counts.size,
            counts.links,
            counts.errors,
            tuple(counts.examples),
            time.monotonic() - started,
            stopped,
        )

    # Failure to open the requested root belongs to the caller. A missing
    # subfolder, on the other hand, should not discard its readable siblings.
    stack = [_Folder(root, os.scandir(_long_path(root)))]
    counts.folders = 1
    next_update = started + 0.15
    try:
        while stack:
            folder = stack[-1]
            if cancel.is_set():
                return snapshot(folder.path, stopped=True)
            if on_progress and time.monotonic() >= next_update:
                on_progress(snapshot(folder.path))
                next_update = time.monotonic() + 0.15
            try:
                entry = next(folder.entries, None)
            except OSError as exc:
                counts.skip(folder.path, exc)
                entry = None

            if entry is None:
                folder.entries.close()
                stack.pop()
                large = folder.size > limit
                if large:
                    on_match(Match(folder.path, folder.size, True, not folder.large_child))
                if stack:
                    stack[-1].size += folder.size
                    stack[-1].large_child |= large
                continue

            try:
                info = entry.stat(follow_symlinks=False)
                # Windows name-surrogate reparse points include junctions
                # and mount points. Cloud placeholders can still be counted.
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) & 0x20000000:
                    counts.links += 1
                    continue
                if stat.S_ISDIR(info.st_mode):
                    child = os.path.join(folder.path, entry.name)
                    stack.append(_Folder(child, os.scandir(entry.path)))
                    counts.folders += 1
                    continue
            except OSError as exc:
                counts.skip(os.path.join(folder.path, entry.name), exc)
                continue
            if stat.S_ISREG(info.st_mode):
                size = info.st_size
                counts.files += 1
                counts.size += size
                folder.size += size
                if size > limit:
                    on_match(Match(os.path.join(folder.path, entry.name), size, False))
    finally:
        for folder in stack:
            folder.entries.close()
    return snapshot(root)
