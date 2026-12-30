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
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.config_path = self.folder / "prefs.json"
        self.app = Window(self.root, config_path=self.config_path)
        self.root.update_idletasks()
        self.addCleanup(self.app.close)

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

    def test_theme_keeps_selection_filter_and_page(self):
        from disk_space_scanner.preferences import Preferences

        app = self.app
        self.assertTrue(app.prefs.dark)
        app.results.extend(Match(str(self.folder / f"item-{n}"), n, False) for n in range(215))
        app.query.set("item")
        app.apply_filter()
        app.switch(False)
        app.next.invoke()
        app.tree.selection_set(app.tree.get_children()[0])
        selected = app.tree.selected()
        app.settings_btn.invoke()
        app.change_setting("dark")
        app.change_setting("large_results")
        self.root.update_idletasks()
        self.assertEqual(app.page, 1)
        self.assertEqual(app.tree.selected(), selected)
        self.assertEqual(app.query.get(), "item")
        self.assertFalse(Preferences.load(self.config_path).dark)
        self.assertTrue(Preferences.load(self.config_path).large_results)
        app.settings_panel.reset.invoke()
        self.assertEqual(Preferences.load(self.config_path), Preferences())
        app.escape()
        self.assertIsNone(app.settings_panel)

    def test_theme_change_during_scan(self):
        app = self.app
        app.location.set(str(self.folder))
        app.unit.set("KB")
        app.amount.set("2")
        (self.folder / "three.bin").write_bytes(bytes(3072))
        app.start()
        app.show_settings()
        app.change_setting("dark")
        self.assertFalse(app.source.enabled)
        self.assertFalse(app.shortcuts[0].enabled)
        self.wait_for_scan()
        self.assertEqual(len(app.rows), 1)
        self.assertTrue(app.shortcuts[0].enabled)

    def test_quick_access_selects_without_scanning(self):
        app = self.app
        app.shortcuts[0].invoke()
        self.assertEqual(app.location.get(), os.path.normpath(app.places[0][2]))
        self.assertFalse(app.running)
        self.assertIsNone(app.stats)

    def test_filter_before_scan_and_clear(self):
        app = self.app
        (self.folder / "video.bin").write_bytes(bytes(2050))
        (self.folder / "other.bin").write_bytes(bytes(3050))
        app.location.set(str(self.folder))
        app.unit.set("KB")
        app.amount.set("1")
        app.switch(False)
        app.query.set("video")
        app.start()
        self.wait_for_scan()
        self.assertEqual([item.name for item in app.rows], ["video.bin"])
        app.search.clear()
        self.assertEqual(app.query.get(), "")

    def test_size_is_opt_in(self):
        from disk_space_scanner.preferences import Preferences

        app = self.app
        app.amount.set("3.5")
        app.unit.set("MB")
        app.location.set(str(self.folder))
        app.show_settings()
        app.change_setting("remember_size")
        app.close_settings()
        app.start()
        self.wait_for_scan()
        saved = Preferences.load(self.config_path)
        self.assertEqual((saved.amount, saved.unit), ("3.5", "MB"))
        self.assertNotIn(self.folder.name, self.config_path.read_text())
        app.show_settings()
        app.change_setting("remember_size")
        self.assertNotIn("amount", self.config_path.read_text())
