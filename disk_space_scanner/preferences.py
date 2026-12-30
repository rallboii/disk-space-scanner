"""User preferences. Never store scan locations, queries, or results."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from disk_space_scanner.scanner import DEFAULT_GB, UNITS, threshold_bytes


def settings_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "Disk Space Scanner" / "settings.json"


@dataclass
class Preferences:
    dark: bool = True
    large_results: bool = False
    remember_size: bool = False
    tips: bool = True
    amount: str = DEFAULT_GB
    unit: str = "GB"

    def remember(self, amount: str, unit: str) -> None:
        if not self.remember_size:
            self.amount, self.unit = DEFAULT_GB, "GB"
            return
        if not isinstance(amount, str) or not isinstance(unit, str) or unit not in UNITS:
            return
        try:
            threshold_bytes(amount, unit)
        except ValueError:
            return
        self.amount, self.unit = amount.strip(), unit

    @classmethod
    def load(cls, path: Path) -> Preferences:
        prefs = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return prefs
        if isinstance(data, dict):
            for name in ("dark", "large_results", "remember_size", "tips"):
                if isinstance(data.get(name), bool):
                    setattr(prefs, name, data[name])
            prefs.remember(data.get("amount"), data.get("unit"))
        return prefs

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        if not self.remember_size:
            del data["amount"], data["unit"]
        with NamedTemporaryFile(
            dir=path.parent, mode="w", encoding="utf-8", delete=False
        ) as stream:
            tmp = Path(stream.name)
            json.dump(data, stream, indent=2)
        try:
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
