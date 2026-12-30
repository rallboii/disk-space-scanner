# Disk Space Scanner

Find large files and the folders that take up the most space on a Windows PC. One scan fills both views. Switch between them, filter by name or path, and jump straight to an item in File Explorer.

![Disk Space Scanner ready to scan a drive with a 10 GB limit](docs/preview.png)

## Quick start

**Windows app** — If you have `Disk Space Scanner.exe`, double-click it. The standalone build includes Python.

**From source** — Download and extract the repository or clone it. With Python 3.11 or later and Tk installed, double-click `run_large_folder_scan.bat`. The app uses the Python standard library and runs with your existing Windows permissions.

1. Select a drive, choose a folder or use **Quick access** to select Downloads, Desktop, Documents or Videos. The initial size limit is 10 GB.
2. Select **Start scan**. The largest results appear first.
3. Double-click a result to show it in Explorer, or use **Export CSV** to save the filtered list.

### Quick settings

Open the gear in the upper-right corner or press **Ctrl+,**. Dark mode and hover tips start on. You can switch to light mode, enlarge result text or remember your last size limit. Changing the appearance keeps the current scan and selection.

### Why show only the deepest folders?

Imagine a 30 GB Videos folder with a 22 GB Trips folder inside it. With a 10 GB limit, **Hide parent folders** shows Trips. This keeps the same files from showing up in a long chain of parent folders. Clear the checkbox to see both totals without rescanning.

Scanning is read-only. The app skips inaccessible items, symbolic links and junctions below the selected root. The status bar shows how many items were skipped. Logical file sizes can differ from space used on disk.

## Terminal

Run these commands from the repository root in PowerShell.

```powershell
# Find the deepest folders larger than 10 GB on C:
py -3 find_large_folders.py C:\

# Find individual downloads larger than 250 MB
py -3 find_large_folders.py "$env:USERPROFILE\Downloads" --size 250 --unit MB --show files
```

See the [user guide](docs/usage.md) for shortcuts, size calculations and export details.

## Development

```powershell
py -3 -m unittest discover -s tests -v
```

The [development guide](docs/development.md) covers the project layout, optional installation and Windows builds. GitHub Actions runs tests on Python 3.11 and 3.13 and builds the Windows executable after successful pushes to `main`.

Scan reports include full paths that may identify people or private folders. Review them before sharing. The repository ignores CSV files by default.
