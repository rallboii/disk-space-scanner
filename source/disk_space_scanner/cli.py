"""Launch the desktop app with no arguments, or scan a path in a terminal."""

from __future__ import annotations

import argparse
import sys

from disk_space_scanner.scanner import DEFAULT_GB, UNITS, Match, format_size, scan, threshold_bytes


def console() -> int:
    parser = argparse.ArgumentParser(description="Find large folders or files.")
    parser.add_argument("path", help="Drive or folder to scan")
    parser.add_argument(
        "--size", default=DEFAULT_GB, help="Find items strictly larger than this value (default 10)"
    )
    parser.add_argument("--unit", type=str.upper, choices=UNITS, default="GB")
    parser.add_argument("--show", choices=["deepest", "folders", "files"], default="deepest")
    args = parser.parse_args()
    try:
        limit = threshold_bytes(args.size, args.unit)
    except ValueError as exc:
        parser.error(str(exc))

    def show(item: Match) -> None:
        include = {
            "deepest": item.deepest,
            "folders": item.is_folder,
            "files": not item.is_folder,
        }
        if include[args.show]:
            print(f"{format_size(item.size):>14}  {item.path}")

    try:
        stats = scan(args.path, limit, show)
    except (OSError, ValueError) as exc:
        print(f"Could not scan {args.path}: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Scan stopped.", file=sys.stderr)
        return 130
    print(
        f"{stats.files:,} files, {stats.folders:,} folders in {stats.elapsed:.1f}s. "
        f"Skipped {stats.links:,} links and {stats.errors:,} errors.",
        file=sys.stderr,
    )
    for reason in stats.examples:
        print(reason, file=sys.stderr)
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.stdout is not None:
        return console()
    from disk_space_scanner.desktop import launch

    launch()
    return 0
