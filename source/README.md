# Run Disk Space Scanner from source

Just want to scan your drive? [Download the Windows app](https://github.com/rallboii/disk-space-scanner/releases/latest/download/DiskSpaceScanner.exe) and double-click it. Python is bundled with the app.

To work on the code, use Python 3.11 or later with Tk on Windows. Open PowerShell in the repository root and run these commands. Stay in the `source` folder for the remaining steps.

```powershell
cd source
py -3 find_large_folders.py
```

## Project layout

| Path | Purpose |
| --- | --- |
| `find_large_folders.py` | Entry point for the desktop app and terminal |
| `run_large_folder_scan.bat` | Double-click launcher for Windows |
| `disk_space_scanner/cli.py` | Argument parsing and output |
| `disk_space_scanner/scanner.py` | Directory traversal, progress, size totals and cancellation |
| `disk_space_scanner/results.py` | Filtering, sorting and CSV export |
| `disk_space_scanner/preferences.py` | Validates and saves local display and size preferences |
| `disk_space_scanner/theme.py`, `quick_settings.py` | Color palettes, title bars and settings controls |
| `disk_space_scanner/desktop.py` | Window, background worker and scan controls |
| `disk_space_scanner/widgets.py`, `result_table.py` | Interface controls and paged results |
| `disk_space_scanner/assets/` | App icons and illustrations |
| `tests/` | Scanner and desktop tests |
| `packaging/windows.spec` | PyInstaller configuration |
| [Windows workflow](../.github/workflows/windows.yml) | Automated tests and builds on GitHub |

## Run tests

```powershell
py -3 -m unittest discover -s tests -v
```

The desktop tests use a hidden Tk window. The symlink test skips when the current account cannot create a symbolic link. All test files live in temporary directories.

## Build the standalone app

Use 64-bit Python 3.13 for the pinned PyInstaller version. The commands below keep build tools in a local virtual environment.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[build]"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm packaging/windows.spec
```

The result is `dist/DiskSpaceScanner.exe`. This build is unsigned. For a new release, test the executable, copy it to the repository root, and attach the same file to the GitHub release. Keep its filename unchanged so the download link works.

For an editable install without the build tools, use `python -m pip install -e .` inside a virtual environment. The installed `disk-space-scanner` command accepts the same arguments as `find_large_folders.py`.

## GitHub Actions

The Windows workflow tests pushes to `main` and pull requests. A successful push to `main` or manual run also creates a downloadable **Disk-Space-Scanner-Windows-x64** artifact. Open the completed workflow run under **Actions** to download it. Publishing a release is a separate step.
