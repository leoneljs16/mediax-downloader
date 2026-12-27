import os
import tempfile
import threading
import time
import unittest

from core.download_manager import DownloadManager
from core.models import MediaFormat, MediaInfo
from core.storage import StorageManager
from database.database import Database


class FakeYDL:
    """Faux yt-dlp piloté par un scénario par URL."""

    def __init__(self, options, state):
        self.options = options
        self.state = state
        self.hook = options["progress_hooks"][0]
        self.outdir = os.path.dirname(options["outtmpl"]["default"])

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def _new_path(self, ext="mp4"):
        with self.state["lock"]:
            self.state["count"] += 1
            number = self.state["count"]
        return os.path.join(self.outdir, f"fichier_{number}.{ext}")

    def extract_info(self, url, download=False):
        behavior = self.state["behaviors"].get(url, "success")
        if behavior == "error":
            path = self._new_path()
            with open(path + ".part", "wb") as handle:
                handle.write(b"partiel")
            self.hook(
                {
                    "status": "downloading",
                    "filename": path,
                    "downloaded_bytes": 10,
                    "total_bytes": 100,
                }
            )
            raise Exception("Video unavailable")
        if behavior == "empty":
            path = self._new_path()
            open(path, "wb").close()
            self.hook(
                {
                    "status": "finished",
                    "filename": path,
                    "downloaded_bytes": 0,
                    "total_bytes": 0,
                }
            )
            return {"requested_downloads": [{"filepath": path}]}
        if behavior == "missing":
            self.hook({"status": "finished", "downloaded_bytes": 10})
            return {"title": "Sans fichier"}

        if behavior in ("slow", "slow_done", "queued_done"):
            with self.state["lock"]:
                self.state["active"] += 1
                self.state["max_active"] = max(
                    self.state["max_active"], self.state["active"]
                )
            path = self._new_path()
            try:
                iterations = 5 if behavior in ("slow_done", "queued_done") else 300
                for index in range(iterations):
                    self.hook(
                        {
                            "status": "downloading",
                            "filename": path,
                            "downloaded_bytes": index,
                            "total_bytes": 100,
                            "speed": 1024,
                            "eta": 2,
                        }
                    )
                    time.sleep(0.02)
            finally:
                with self.state["lock"]:
                    self.state["active"] -= 1
            if behavior == "slow":
                return {"requested_downloads": []}
            with open(path, "wb") as handle:
                handle.write(b"x" * 100)
            self.hook(
                {
                    "status": "finished",
                    "filename": path,
                    "downloaded_bytes": 100,
                    "total_bytes": 100,
                }
            )
            return {"requested_downloads": [{"filepath": path}]}

        # succès standard
        path = self._new_path()
        self.hook(
            {
                "status": "downloading",
                "filename": path,
                "downloaded_bytes": 50,
                "total_bytes": 100,
                "speed": 2048,
                "eta": 1,
            }
        )
        with open(path, "wb") as handle:
            handle.write(b"x" * 100)
        self.hook(
            {
                "status": "finished",
                "filename": path,
                "downloaded_bytes": 100,
                "total_bytes": 100,
            }
        )
        return {"requested_downloads": [{"filepath": path}]}


class DownloadManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.download_dir = os.path.join(self.root, "Telechargements")
        self.db = Database(os.path.join(self.root, "base.db"))
        self.storage = StorageManager(
            self.db,
            android=False,
            candidates=lambda: [
                ("downloads", "Téléchargements", self.download_dir, True)
            ],
        )
        self.state = {
            "behaviors": {},
            "lock": threading.Lock(),
            "count": 0,
            "active": 0,
            "max_active": 0,
        }
        self.dm = self.make_manager(max_concurrent=2)
        self.events = []
        self.events_lock = threading.Lock()
        self.dm.add_listener(self._listener)
        self.info = MediaInfo(
            platform_key="youtube",
            title="Vidéo de test",
            webpage_url="https://youtu.be/abc",
            duration=120,
        )
        self.video = MediaFormat(
            "22",
            "video",
            "720p • MP4",
            "mp4",
            height=720,
            filesize=100,
            vcodec="avc1",
            acodec="mp4a",
            duration_hint=120,
        )
        self.audio = MediaFormat(
            "140",
            "audio",
            "Audio M4A",
            "m4a",
            abr=128,
            filesize=100,
            acodec="mp4a",
            duration_hint=120,
        )

    def tearDown(self):
        try:
            self.dm.shutdown(timeout=1.0)
        except Exception:
            pass
        try:
            self.db.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def make_manager(self, max_concurrent=2):
        return DownloadManager(
            self.storage,
            self.db,
            max_concurrent=max_concurrent,
            ydl_factory=lambda options: FakeYDL(options, self.state),
        )

    def _listener(self, event, payload):
        with self.events_lock:
            self.events.append((event, payload))

    def wait_until(self, predicate, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if predicate():
                return True
            time.sleep(0.02)
        return bool(predicate())

    def wait_event(self, task_id, status, timeout=5.0):
        def check():
            with self.events_lock:
                for event, payload in self.events:
                    if (
                        event == "update"
                        and payload is not None
                        and payload.id == task_id
                        and payload.status == status
                    ):
                        return True
            return False

        return self.wait_until(check, timeout)

    def wait_thread_done(self, task_id, timeout=3.0):
        return self.wait_until(
            lambda: task_id not in self.dm._cancel_events, timeout
        )

    def latest_task(self, task_id):
        with self.events_lock:
            found = None
            for event, payload in self.events:
                if event == "update" and payload is not None and payload.id == task_id:
                    found = payload
            return found

    # ------------------------------------------------------------------ tests
    def test_successful_download_creates_file_and_library_entry(self):
        task = self.dm.start_download("https://youtu.be/ok", "youtube", self.info, self.video)
        self.assertEqual(task.status, "queued")
        self.assertTrue(self.wait_event(task.id, "completed"))
        self.assertTrue(self.wait_thread_done(task.id))
        saved = self.db.get_download(task.id)
        self.assertEqual(saved.status, "completed")
        self.assertEqual(saved.progress, 100.0)
        self.assertEqual(saved.total_bytes, 100)
        self.assertEqual(saved.downloaded_bytes, 100)
        self.assertTrue(os.path.isfile(saved.filepath))
        with open(saved.filepath, "rb") as handle:
            self.assertEqual(handle.read(), b"x" * 100)
        items = self.db.list_library()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].download_id, task.id)
        self.assertEqual(items[0].title, "Vidéo de test")
        self.assertEqual(items[0].platform, "youtube")
        self.assertEqual(items[0].kind, "video")
        self.assertEqual(items[0].ext, "mp4")
        self.assertEqual(items[0].size, 100)
        self.assertTrue(any(e == "library_changed" for e, _ in self.events))
        self.assertIsNotNone(self.latest_task(task.id))

    def test_error_is_translated_and_partial_file_cleaned(self):
        url = "https://youtu.be/err"
        self.state["behaviors"][url] = "error"
        task = self.dm.start_download(url, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "error"))
        self.assertTrue(self.wait_thread_done(task.id))
        saved = self.db.get_download(task.id)
        self.assertEqual(saved.status, "error")
        self.assertIn("disponible", saved.error.lower())
        leftovers = [
            name for name in os.listdir(self.storage.download_dir)
            if name.endswith(".part") or name.startswith("fichier_")
        ]
        self.assertEqual(leftovers, [])
        self.assertEqual(self.db.list_library(), [])

    def test_empty_or_missing_file_fails(self):
        url_empty = "https://youtu.be/empty"
        self.state["behaviors"][url_empty] = "empty"
        task = self.dm.start_download(url_empty, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "error"))
        self.assertTrue(self.wait_thread_done(task.id))
        saved = self.db.get_download(task.id)
        self.assertIn("vide", saved.error.lower())
        leftovers = [
            name for name in os.listdir(self.storage.download_dir)
            if name.startswith("fichier_")
        ]
        self.assertEqual(leftovers, [])

        url_missing = "https://youtu.be/missing"
        self.state["behaviors"][url_missing] = "missing"
        task2 = self.dm.start_download(url_missing, "youtube", self.info, self.audio)
        self.assertTrue(self.wait_event(task2.id, "error"))
        self.assertTrue(self.wait_thread_done(task2.id))
        saved2 = self.db.get_download(task2.id)
        self.assertIn("introuvable", saved2.error.lower())

    def test_cancel_active_download_and_remove_rules(self):
        url = "https://youtu.be/slow"
        self.state["behaviors"][url] = "slow"
        task = self.dm.start_download(url, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "downloading"))
        ok, message = self.dm.remove_task(task.id)
        self.assertFalse(ok)
        self.assertTrue(message)
        self.assertTrue(self.dm.cancel(task.id))
        self.assertTrue(self.wait_event(task.id, "canceled"))
        self.assertTrue(self.wait_thread_done(task.id))
        saved = self.db.get_download(task.id)
        self.assertEqual(saved.status, "canceled")
        self.assertFalse(self.dm.cancel(task.id))
        leftovers = [
            name for name in os.listdir(self.storage.download_dir)
            if name.startswith("fichier_")
        ]
        self.assertEqual(leftovers, [])
        ok, _ = self.dm.remove_task(task.id)
        self.assertTrue(ok)
        self.assertIsNone(self.db.get_download(task.id))

    def test_retry_after_error_then_complete_and_remove_keeps_library(self):
        url = "https://youtu.be/retry"
        self.state["behaviors"][url] = "error"
        task = self.dm.start_download(url, "youtube", self.info, self.audio)
        self.assertTrue(self.wait_event(task.id, "error"))
        self.assertTrue(self.wait_thread_done(task.id))
        self.assertFalse(self.dm.retry("inconnue"))
        self.state["behaviors"][url] = "success"
        self.assertTrue(self.dm.retry(task.id))
        self.assertTrue(self.wait_event(task.id, "completed"))
        self.assertTrue(self.wait_thread_done(task.id))
        saved = self.db.get_download(task.id)
        self.assertEqual(saved.status, "completed")
        self.assertEqual(saved.kind, "audio")
        self.assertEqual(len(self.db.list_library()), 1)
        self.assertFalse(self.dm.retry(task.id))
        ok, message = self.dm.remove_task(task.id)
        self.assertTrue(ok)
        self.assertIn("bibliothèque", message)
        self.assertIsNone(self.db.get_download(task.id))
        self.assertEqual(len(self.db.list_library()), 1)
        self.assertTrue(os.path.isfile(saved.filepath))
        self.assertEqual(self.dm.remove_task(task.id)[0], False)

    def test_retry_active_is_refused(self):
        url = "https://youtu.be/slow2"
        self.state["behaviors"][url] = "slow"
        task = self.dm.start_download(url, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "downloading"))
        self.assertFalse(self.dm.retry(task.id))
        self.dm.cancel(task.id)
        self.assertTrue(self.wait_event(task.id, "canceled"))
        self.assertTrue(self.wait_thread_done(task.id))

    def test_semaphore_limits_concurrent_downloads(self):
        manager = self.make_manager(max_concurrent=1)
        events = []
        lock = threading.Lock()

        def listener(event, payload):
            with lock:
                events.append((event, payload))

        manager.add_listener(listener)
        url1 = "https://youtu.be/q1"
        url2 = "https://youtu.be/q2"
        self.state["behaviors"][url1] = "queued_done"
        self.state["behaviors"][url2] = "queued_done"
        t1 = manager.start_download(url1, "youtube", self.info, self.video)
        t2 = manager.start_download(url2, "youtube", self.info, self.audio)

        def done(task_id):
            with lock:
                return any(
                    e == "update" and p is not None and p.id == task_id
                    and p.status == "completed"
                    for e, p in events
                )

        end = time.time() + 6
        while time.time() < end and not (done(t1.id) and done(t2.id)):
            time.sleep(0.02)
        self.assertTrue(done(t1.id))
        self.assertTrue(done(t2.id))
        self.assertEqual(self.state["max_active"], 1)
        manager.shutdown(timeout=1.0)

    def test_shutdown_leaves_interrupted_and_recovers(self):
        url = "https://youtu.be/slowshutdown"
        self.state["behaviors"][url] = "slow"
        task = self.dm.start_download(url, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "downloading"))
        self.dm.shutdown(timeout=2.0)
        self.assertNotIn(task.id, self.dm._cancel_events)
        saved = self.db.get_download(task.id)
        self.assertEqual(saved.status, "downloading")
        self.assertGreaterEqual(self.dm.recover_interrupted(), 1)
        self.assertEqual(self.db.get_download(task.id).status, "interrupted")

    def test_queued_task_error_then_removed_or_retried(self):
        url = "https://youtu.be/queued_error"
        self.state["behaviors"][url] = "error"
        task = self.dm.start_download(url, "youtube", self.info, self.video)
        self.assertTrue(self.wait_event(task.id, "error"))
        self.assertTrue(self.wait_thread_done(task.id))
        ok, _ = self.dm.remove_task(task.id)
        self.assertTrue(ok)
        self.assertIsNone(self.db.get_download(task.id))


if __name__ == "__main__":
    unittest.main()
