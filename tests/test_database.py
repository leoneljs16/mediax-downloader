import os
import sqlite3
import tempfile
import time
import unittest

from core.models import DownloadTask, LibraryItem
from database.database import Database


def make_task(task_id="t1", status="queued", created_at=None):
    now = created_at if created_at is not None else time.time()
    return DownloadTask(
        id=task_id,
        url="https://youtu.be/abc",
        platform="youtube",
        title="Titre",
        format_id="22",
        format_label="720p",
        kind="video",
        ext="mp4",
        status=status,
        progress=10.0,
        downloaded_bytes=1024,
        total_bytes=2048,
        speed=100.0,
        eta=3,
        filepath="/tmp/file.mp4",
        error="",
        duration=120,
        created_at=now,
        updated_at=now,
    )


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sub", "test.db")
        self.db = Database(self.path)

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def test_downloads_crud_and_ordering(self):
        self.db.save_download(make_task("a", created_at=100))
        self.db.save_download(make_task("b", created_at=200, status="downloading"))
        tasks = self.db.list_downloads()
        self.assertEqual([t.id for t in tasks], ["b", "a"])
        self.assertEqual(tasks[0].status, "downloading")
        self.assertEqual(tasks[0].progress, 10.0)
        self.assertEqual(self.db.get_download("a").title, "Titre")
        self.assertIsNone(self.db.get_download("absent"))
        self.assertEqual(len(self.db.list_downloads(limit=1)), 1)
        self.assertTrue(self.db.delete_download("a"))
        self.assertFalse(self.db.delete_download("a"))

    def test_mark_interrupted_only_active(self):
        self.db.save_download(make_task("q", status="queued"))
        self.db.save_download(make_task("d", status="downloading"))
        self.db.save_download(make_task("f", status="finalizing"))
        self.db.save_download(make_task("done", status="completed"))
        self.db.save_download(make_task("err", status="error"))
        count = self.db.mark_interrupted_downloads(now=500)
        self.assertEqual(count, 3)
        for task_id in ("q", "d", "f"):
            task = self.db.get_download(task_id)
            self.assertEqual(task.status, "interrupted")
            self.assertEqual(task.eta, None)
            self.assertEqual(task.speed, 0.0)
            self.assertEqual(task.updated_at, 500)
            self.assertTrue(task.error)
        self.assertEqual(self.db.get_download("done").status, "completed")
        self.assertEqual(self.db.get_download("err").status, "error")

    def test_library_upsert_stats_and_delete(self):
        item = LibraryItem(
            title="Vidéo",
            platform="youtube",
            filepath="/tmp/a.mp4",
            kind="video",
            ext="mp4",
            size=1000,
            created_at=100,
        )
        first_id = self.db.save_library_item(item)
        self.assertIsNotNone(item.id)
        item2 = LibraryItem(
            title="Vidéo modifiée",
            platform="youtube",
            filepath="/tmp/a.mp4",
            kind="video",
            ext="mp4",
            size=2000,
            created_at=100,
        )
        second_id = self.db.save_library_item(item2)
        self.assertEqual(first_id, second_id)
        items = self.db.list_library()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Vidéo modifiée")
        self.assertEqual(items[0].size, 2000)
        self.db.save_library_item(
            LibraryItem(title="Audio", platform="tiktok", filepath="/tmp/b.m4a",
                        kind="audio", ext="m4a", size=500, created_at=200)
        )
        self.assertEqual(self.db.library_stats(), (2, 2500))
        self.assertEqual(len(self.db.list_library()), 2)
        self.assertTrue(self.db.delete_library_item(first_id))
        self.assertFalse(self.db.delete_library_item(first_id))
        self.assertEqual(self.db.library_stats(), (1, 500))

    def test_settings_persist_after_reopen(self):
        self.assertEqual(self.db.get_setting("theme", "dark"), "dark")
        self.db.set_setting("theme", "light")
        self.assertEqual(self.db.get_setting("theme"), "light")
        self.db.set_setting("theme", "dark")
        self.db.close()
        reopened = Database(self.path)
        try:
            self.assertEqual(reopened.get_setting("theme"), "dark")
        finally:
            reopened.close()

    def test_closed_database_rejects_operations(self):
        self.db.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            self.db.list_downloads()
        self.db.close()


if __name__ == "__main__":
    unittest.main()
