"""Build a standalone Windows GUI with PyInstaller."""

from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "disk_space_scanner" / "assets"

analysis = Analysis(
    [str(root / "find_large_folders.py")],
    pathex=[str(root)],
    datas=[(str(assets), "disk_space_scanner/assets")],
)

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="Disk Space Scanner",
    console=False,
    upx=False,
    icon=str(assets / "scanner.ico"),
)
