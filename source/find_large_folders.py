"""Run the scanner directly from a checkout or as a Windows executable."""

from disk_space_scanner.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
