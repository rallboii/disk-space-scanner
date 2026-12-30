# Development

Start in the repository root. You can run the app and tests directly from a checkout with 64-bit Python 3.11 or later and Tk on Windows.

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
| `.github/workflows/windows.yml` | Windows tests and builds on GitHub |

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

The result is `dist/Disk Space Scanner.exe`. This build is unsigned. Keep generated files out of commits. To distribute a build, attach the executable to a GitHub release.

For an editable install without the build tools, use `python -m pip install -e .` inside a virtual environment. The installed `disk-space-scanner` command accepts the same arguments as `find_large_folders.py`.

## GitHub Actions

The Windows workflow tests pushes to `main` and pull requests. A successful push to `main` or manual run also creates a downloadable **Disk-Space-Scanner-Windows-x64** artifact. Open the completed workflow run under **Actions** to download it. Publishing a release is a separate step.
