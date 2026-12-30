"""Exercise the desktop controller with a hidden window and local test data."""

import csv
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from disk_space_scanner.scanner import Match


@unittest.skipUnless(os.name == "nt", "Windows desktop")
class DesktopTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk

        from disk_space_scanner.desktop import Window

        self.root = tk.Tk()
        self.root.withdraw()
        self.app = Window(self.root)
        self.root.update_idletasks()
        self.addCleanup(self.app.close)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def wait_for_scan(self):
        deadline = time.monotonic() + 5
        while self.app.running and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertFalse(self.app.running)

    def test_choice_is_available_after_popup_returns(self):
        field = self.app.units
        with patch.object(field.menu, "tk_popup"):
            field.popup()
        field.menu.invoke(0)
        self.assertEqual(self.app.unit.get(), "KB")

    def test_scan_tabs_filter_and_export(self):
        app = self.app
        (self.folder / "one.dat").write_bytes(bytes(1025))
        (self.folder / "two.dat").write_bytes(bytes(1024))
        app.location.set(str(self.folder))
        app.amount.set("1")
        app.unit.set("KB")
        app.action.invoke()
        self.wait_for_scan()
        self.assertEqual([x.path for x in app.rows], [str(self.folder)])
        app.switch(False)
        self.assertEqual([x.name for x in app.rows], ["one.dat"])
        app.query.set("missing")
        app.reset_page()
        self.assertFalse(app.rows)
        app.query.set("ONE")
        output = self.folder / "export.csv"
        with patch(
            "disk_space_scanner.desktop.filedialog.asksaveasfilename", return_value=str(output)
        ):
            app.export()
        with output.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]["Bytes"], "1025")
        self.assertEqual(rows[0]["Name"], "one.dat")

    def test_paged_export(self):
        app = self.app
        app.results.extend(Match(str(self.folder / f"item-{n}"), n, False) for n in range(215))
        app.switch(False)
        app.next.invoke()
        self.assertEqual(len(app.tree.get_children()), 15)
        app.prev.invoke()
        self.assertEqual(len(app.tree.get_children()), 200)
        output = self.folder / "pages.csv"
        with patch(
            "disk_space_scanner.desktop.filedialog.asksaveasfilename", return_value=str(output)
        ):
            app.export()
        with output.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 215)

    def test_bad_path_releases_controls(self):
        app = self.app
        app.location.set(str(self.folder / "does-not-exist"))
        app.start()
        self.wait_for_scan()
        self.assertTrue(app.failure)
        self.assertTrue(app.source.enabled)
        self.assertTrue(app.action.enabled)
