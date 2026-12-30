"""Filtering, sorting and spreadsheet-friendly export of scan results."""

from __future__ import annotations

import csv
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TextIO

from disk_space_scanner.scanner import Match, format_size


@dataclass
class Results:
    files: list[Match] = field(default_factory=list)
    folders: list[Match] = field(default_factory=list)
    deepest: list[Match] = field(default_factory=list)

    def extend(self, batch: Iterable[Match]) -> None:
        for item in batch:
            if item.is_folder:
                self.folders.append(item)
                if item.deepest:
                    self.deepest.append(item)
            else:
                self.files.append(item)

    def select(
        self, folders: bool, deepest: bool, query: str, column: str, descending: bool
    ) -> list[Match]:
        items = self.files
        if folders:
            items = self.deepest if deepest else self.folders
        needle = query.strip().casefold()
        if needle:
            items = [item for item in items if needle in item.path.casefold()]
        key = {
            "Name": lambda item: item.name.casefold(),
            "Size": lambda item: item.size,
            "Location": lambda item: os.path.dirname(item.path).casefold(),
        }[column]
        return sorted(items, key=key, reverse=descending)


def write_csv(stream: TextIO, rows: Iterable[Match]) -> None:
    writer = csv.writer(stream)
    writer.writerow(["Type", "Name", "Size", "Bytes", "Full path"])
    for item in rows:
        # Keep names such as "=1+2" from becoming spreadsheet formulas.
        name = item.name
        if name.lstrip().startswith(("=", "+", "-", "@")) or name.startswith(("\t", "\r", "\n")):
            name = "'" + name
        writer.writerow(
            [
                "Folder" if item.is_folder else "File",
                name,
                format_size(item.size),
                item.size,
                item.path,
            ]
        )
