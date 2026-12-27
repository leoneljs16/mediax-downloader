import os
import tempfile
import unittest

from core.storage import StorageManager
from database.database import Database


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.db = Database(os.path.join(self.root, "test.db"))
        self.downloads = os.path.join(self.root, "Downloads", "MediaX")
        self.internal = os.path.join(self.root, "Internal", "MediaX")
        self.other = os.path.join(self.root, "Other", "MediaX")
        self.candidates = lambda: [
            ("downloads", "Téléchargements", self.downloads, True),
            ("internal", "Application", self.internal, False),
        ]
        self.storage = StorageManager(self.db, android=False, candidates=self.candidates)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def test_default_dir_and_available_locations(self):
        self.assertEqual(self.storage.download_dir, os.path.abspath(self.downloads))
        self.assertTrue(os.path.isdir(self.storage.download_dir))
        locations = self.storage.available_locations()
        self.assertEqual([loc.key for loc in locations], ["downloads", "internal"])
        self.assertTrue(locations[0].writable)
        self.assertEqual(self.db.get_setting("download_dir"), self.storage.download_dir)

    def test_set_download_dir_validation(self):
        ok, msg = self.storage.set_download_dir(self.other)
        self.assertTrue(ok, msg)
        self.assertEqual(self.storage.download_dir, os.path.abspath(self.other))
        self.assertEqual(self.db.get_setting("download_dir"), os.path.abspath(self.other))
        self.assertIn(os.path.abspath(self.other), self.storage._known_dirs)

        ok, msg = self.storage.set_download_dir("")
        self.assertFalse(ok)
        ok, msg = self.storage.set_download_dir("/")
        self.assertFalse(ok)
        file_path = os.path.join(self.root, "fichier.txt")
        with open(file_path, "w") as handle:
            handle.write("x")
        ok, msg = self.storage.set_download_dir(file_path)
        self.assertFalse(ok)
        self.assertIn("fichier", msg)

    def test_saved_invalid_dir_falls_back_to_default(self):
        self.db.set_setting("download_dir", "/")
        storage = StorageManager(self.db, android=False, candidates=self.candidates)
        self.assertEqual(storage.download_dir, os.path.abspath(self.downloads))

    def test_delete_file_only_inside_mediax_dirs(self):
        inside = os.path.join(self.storage.download_dir, "video.mp4")
        with open(inside, "w") as handle:
            handle.write("data")
        outside = os.path.join(self.root, "outside.mp4")
        with open(outside, "w") as handle:
            handle.write("data")
        self.assertTrue(self.storage.is_inside_download_dir(inside))
        ok, msg = self.storage.delete_file(outside)
        self.assertFalse(ok)
        self.assertTrue(os.path.exists(outside))
        ok, msg = self.storage.delete_file(inside)
        self.assertTrue(ok, msg)
        self.assertFalse(os.path.exists(inside))
        ok, msg = self.storage.delete_file(inside)
        self.assertTrue(ok)
        ok, msg = self.storage.delete_file("")
        self.assertFalse(ok)
        ok, msg = self.storage.delete_file(self.storage.download_dir)
        self.assertFalse(ok)
        self.assertTrue(os.path.isdir(self.storage.download_dir))

    def test_delete_refuses_symlink_escape(self):
        outside = os.path.join(self.root, "secret.txt")
        with open(outside, "w") as handle:
            handle.write("secret")
        link = os.path.join(self.storage.download_dir, "lien.mp4")
        os.symlink(outside, link)
        ok, msg = self.storage.delete_file(link)
        self.assertFalse(ok)
        self.assertTrue(os.path.exists(outside))

    def test_free_space_check(self):
        total, used, free = self.storage.disk_stats()
        self.assertTrue(total is None or total > 0)
        self.storage.free_space = lambda: 10 * 1024 * 1024
        ok, msg = self.storage.check_free_space(4 * 1024 * 1024)
        self.assertTrue(ok, msg)
        ok, msg = self.storage.check_free_space(6 * 1024 * 1024)
        self.assertFalse(ok)
        self.assertIn("Espace", msg)
        self.assertTrue(self.storage.check_free_space(0)[0])
        self.storage.free_space = lambda: None
        self.assertTrue(self.storage.check_free_space(10**12)[0])

    def test_scan_file_and_ensure_dir(self):
        self.storage.scan_file(os.path.join(self.storage.download_dir, "absent.mp4"))
        ok, msg = self.storage.ensure_dir(self.other)
        self.assertTrue(ok, msg)
        self.assertTrue(os.path.isdir(self.other))

    def test_android_candidates_are_safe_without_android(self):
        self.db.set_setting("download_dir", "")
        storage = StorageManager(self.db, android=True, candidates=lambda: [
            ("public", "Public", os.path.join(self.root, "Public"), False)
        ])
        self.assertEqual(storage.download_dir, os.path.abspath(os.path.join(self.root, "Public")))
        self.assertTrue(os.path.isdir(storage.download_dir))


if __name__ == "__main__":
    unittest.main()
