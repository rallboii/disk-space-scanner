import csv
import io
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from disk_space_scanner.results import Results, write_csv
from disk_space_scanner.scanner import Match, format_size, normalize_path, scan, threshold_bytes


class ScanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.matches = []

    def make_file(self, name, size):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(size))

    def test_deepest_and_all_totals(self):
        self.make_file("A/B/C/a.bin", 60)
        self.make_file("A/B/C/b.bin", 41)
        self.make_file("A/B/D/movie.bin", 201)
        self.make_file("A/other.txt", 30)
        self.make_file("limit.bin", 100)
        stats = scan(str(self.root), 100, self.matches.append)
        self.assertEqual((stats.files, stats.folders, stats.size), (5, 5, 432))
        self.assertEqual({m.name for m in self.matches if m.deepest}, {"C", "D"})
        self.assertEqual([m.size for m in self.matches if not m.is_folder], [201])
        totals = {m.name: m.size for m in self.matches if m.is_folder}
        self.assertEqual(totals, {"C": 101, "D": 201, "B": 302, "A": 332, self.root.name: 432})

    def test_ties_do_not_qualify(self):
        self.make_file("folder/file", 10)
        scan(str(self.root), 10, self.matches.append)
        self.assertFalse(self.matches)

    def test_empty_root(self):
        stats = scan(str(self.root), 1, self.matches.append)
        self.assertEqual(stats.files, 0)
        self.assertEqual(stats.folders, 1)
        self.assertFalse(self.matches)

    def test_root_can_be_deepest(self):
        self.make_file("a/1", 10)
        self.make_file("b/2", 10)
        scan(str(self.root), 10, self.matches.append)
        self.assertEqual(self.matches, [Match(str(self.root), 20, True, True)])

    def test_unavailable_root_is_an_error(self):
        with self.assertRaises(OSError):
            scan(str(self.root / "missing"), 10, self.matches.append)

    def test_unreadable_subfolder_preserves_siblings(self):
        self.make_file("private/missing.bin", 100)
        self.make_file("ok.bin", 60)
        scandir = os.scandir

        def restricted(path):
            if os.path.basename(path) == "private":
                raise PermissionError(13, "Access denied")
            return scandir(path)

        with patch("disk_space_scanner.scanner.os.scandir", restricted):
            stats = scan(str(self.root), 10, self.matches.append)
        self.assertEqual((stats.errors, stats.files, stats.size), (1, 1, 60))
        self.assertIn("private", stats.examples[0])
        self.assertEqual(self.matches[-1].size, 60)

    def test_stop_does_not_publish_unfinished_folders(self):
        self.make_file("sub/a", 11)
        self.make_file("sub/b", 12)
        event = threading.Event()

        def first(item):
            self.matches.append(item)
            event.set()

        stats = scan(str(self.root), 10, first, event)
        self.assertTrue(stats.stopped)
        self.assertEqual(len(self.matches), 1)
        self.assertFalse(self.matches[0].is_folder)

    def test_consumer_error_is_not_a_skipped_file(self):
        self.make_file("a", 11)

        def fail(_):
            raise OSError("Output failed")

        with self.assertRaisesRegex(OSError, "Output failed"):
            scan(str(self.root), 10, fail)

    def test_symlink_loop(self):
        self.make_file("a", 40)
        try:
            os.symlink(self.root, self.root / "link", target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        stats = scan(str(self.root), 10, self.matches.append)
        self.assertEqual((stats.files, stats.links), (1, 1))


class SettingsTests(unittest.TestCase):
    def test_size_conversion(self):
        self.assertEqual(threshold_bytes("10", "GB"), 10 * 1024**3)
        self.assertEqual(threshold_bytes("0,5", "MB"), 524288)
        self.assertEqual(threshold_bytes("1.2", "KB"), 1228)
        self.assertEqual(format_size(1024**3), "1.00 GB")

    def test_bad_values(self):
        for value in ("0", "-1", "", "invalid", "NaN", "inf", "1e1000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                threshold_bytes(value, "MB")
        with self.assertRaises(ValueError):
            normalize_path(" ")

    @unittest.skipUnless(os.name == "nt", "Windows paths")
    def test_drive_root(self):
        self.assertEqual(normalize_path("D:"), "D:\\")
        self.assertEqual(normalize_path('"C:\\Program Files"'), r"C:\Program Files")
        self.assertEqual(normalize_path(r"\\server\share"), "\\\\server\\share\\")
        with self.assertRaises(ValueError):
            normalize_path("D:relative")


class ResultTests(unittest.TestCase):
    def test_filter_and_sort(self):
        data = Results()
        folder = Match("Folder", 123, True, True)
        parent = Match("Parent", 234, True)
        file_a = Match(os.path.join("Folder", "a"), 80, False)
        file_b = Match(os.path.join("Folder", "b"), 43, False)
        data.extend([folder, parent, file_b, file_a])
        self.assertEqual(data.select(True, True, "", "Name", False), [folder])
        self.assertEqual(data.select(True, False, "", "Size", True), [parent, folder])
        self.assertEqual(data.select(False, True, "fOLDER", "Name", False), [file_a, file_b])
        self.assertEqual(data.select(False, True, "b", "Name", False), [file_b])

    def test_csv_quotes_and_protects_names(self):
        output = io.StringIO()
        item = Match(os.path.abspath("=é,a.bin"), 42, False)
        write_csv(output, [item])
        row = list(csv.reader(io.StringIO(output.getvalue())))[1]
        self.assertEqual(row, ["File", "'=é,a.bin", "42 B", "42", item.path])
