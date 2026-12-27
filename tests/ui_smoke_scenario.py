"""Scénario UI headless exécuté dans un sous-processus par test_ui_smoke."""

from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WORK = tempfile.mkdtemp(prefix="mediax_ui_smoke_")
os.environ["HOME"] = WORK
os.environ["MEDIAX_DATA_DIR"] = os.path.join(WORK, "data")
os.environ["MEDIAX_NO_RESIZE"] = "1"
os.environ["KIVY_NO_ARGS"] = "1"
os.environ.setdefault("SDL_VIDEODRIVER", "offscreen")

from kivy.clock import Clock
from kivy.config import Config
from kivy.metrics import dp

Config.set("graphics", "width", "420")
Config.set("graphics", "height", "900")
Config.set("graphics", "resizable", "0")

from core.download_manager import DownloadManager
from core.errors import AnalysisError
from core.models import MediaFormat, MediaInfo
from main import MediaXApp
from tests.test_download_manager import FakeYDL

OUT = os.environ.get("MEDIAX_SMOKE_OUT", os.path.join(WORK, "result.json"))


def fake_analyze(url, platform_key=""):
    if "error" in url:
        raise AnalysisError("drm", "Ce contenu est protégé par DRM.")
    return MediaInfo(
        platform_key=platform_key or "youtube",
        title="Vidéo de démonstration avec un titre assez long pour tester le retour à la ligne",
        webpage_url=url,
        uploader="Chaîne de test",
        duration=245,
        formats_video=[
            MediaFormat(
                "137",
                "video",
                "1080p • MP4",
                "mp4",
                height=1080,
                width=1920,
                fps=30,
                filesize=80 * 1024 * 1024,
                vcodec="avc1",
                acodec="mp4a",
                duration_hint=245,
            ),
            MediaFormat(
                "22",
                "video",
                "720p60 • MP4",
                "mp4",
                height=720,
                width=1280,
                fps=60,
                filesize=40 * 1024 * 1024,
                vcodec="avc1",
                acodec="mp4a",
                duration_hint=245,
            ),
        ],
        formats_audio=[
            MediaFormat(
                "140",
                "audio",
                "Audio M4A",
                "m4a",
                filesize=4 * 1024 * 1024,
                abr=128,
                acodec="mp4a",
                duration_hint=245,
            )
        ],
        playlist_item=True,
    )


class SmokeApp(MediaXApp):
    def build(self):
        root = super().build()
        old = self.dm
        if old is not None:
            try:
                old.shutdown(timeout=0.1)
            except Exception:
                pass
        self._fake_state = {
            "behaviors": {},
            "lock": __import__("threading").Lock(),
            "count": 0,
            "active": 0,
            "max_active": 0,
        }
        self.dm = DownloadManager(
            self.storage,
            self.db,
            max_concurrent=2,
            ydl_factory=lambda options: FakeYDL(options, self._fake_state),
        )
        self.dm.add_listener(self._on_manager_event)
        return root

    def analyze_url(self, url, platform_key=""):
        return fake_analyze(url, platform_key)


app = SmokeApp()
result = {"status": "error", "error": ""}


def save(status, error="", **extra):
    result["status"] = status
    result["error"] = error
    result.update(extra)
    try:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False)
    except Exception:
        pass


def finish_ok(**extra):
    save("ok", "", **extra)
    Clock.schedule_once(lambda _dt: app.stop(), 0.05)


def fail(exc):
    if result["status"] == "ok":
        return
    save("error", f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")
    try:
        Clock.schedule_once(lambda _dt: app.stop(), 0.05)
    except Exception:
        pass


def wait_for(predicate, on_ready, label, timeout=6.0):
    deadline = time.time() + timeout

    def poll(_dt):
        try:
            if predicate():
                on_ready()
                return
            if time.time() > deadline:
                raise TimeoutError(f"délai dépassé: {label}")
            Clock.schedule_once(poll, 0.05)
        except Exception as exc:
            fail(exc)

    Clock.schedule_once(poll, 0.05)


state = {}


def stages():
    root = app.root_widget

    def stage_screens():
        names = [s.name for s in root.sm.screens]
        assert names == ["home", "analysis", "downloads", "library", "settings"], names
        assert root.sm.current == "home"
        assert root.nav.height == dp(62) and root.nav.opacity == 1.0
        home = root.sm.get_screen("home")
        home.refresh()
        home.url_field.text = "not a url"
        assert home._detect_label.text == "Lien invalide."
        home._analyse()
        assert home._error_label.parent is not None
        home.url_field.text = "https://example.com/page"
        assert home._detect_label.text == "Plateforme non prise en charge."
        assert home._error_label.parent is None
        home._analyse()
        assert home._error_label.parent is not None
        home.url_field.text = "https://www.youtube.com/watch?v=demo"
        assert home._error_label.parent is None
        assert home._detect_label.text.startswith("YouTube détecté")
        home._analyse()
        assert root.sm.current == "analysis"

    def stage_analysis_ready():
        analysis = root.sm.get_screen("analysis")
        assert not analysis.loading
        assert analysis.error_code == ""
        assert analysis.info is not None
        assert analysis.info.title.startswith("Vidéo de démonstration")
        assert root.nav.height == 0 and root.nav.opacity == 0.0
        assert len(analysis._format_cards) == 2
        analysis._select_format("video", "22")
        assert analysis.selected_format_id == "22"
        analysis._select_kind("audio")
        assert analysis.selected_kind == "audio"
        assert analysis.selected_format_id == "140"
        analysis._select_kind("video")
        assert analysis.selected_kind == "video"
        analysis._select_format("video", "22")
        analysis._download()
        assert root.sm.current == "downloads"

    def stage_download_done():
        screen = root.sm.get_screen("downloads")
        assert root.nav.height == dp(62) and root.nav.opacity == 1.0
        assert len(screen._cards) == 1
        refs = next(iter(screen._cards.values()))
        assert refs["status_value"] == "completed"
        assert refs["error"] is None
        assert refs["percent"].text == "100 %"
        assert len(refs["actions"].children) == 3
        assert "MP4" in refs["meta"].text
        saved = app.db.list_downloads(limit=10)[0]
        assert saved.status == "completed" and saved.progress == 100.0
        assert saved.filepath and os.path.isfile(saved.filepath)
        assert os.path.getsize(saved.filepath) == 100
        assert len(app.db.list_library()) == 1
        state["download_status"] = saved.status
        state["download_size"] = os.path.getsize(saved.filepath)
        state["actions"] = len(refs["actions"].children)
        root.go("library")

    def stage_library():
        library = root.sm.get_screen("library")
        assert root.sm.current == "library"
        library.refresh()
        assert len(app.db.list_library()) == 1
        assert library.kind_filter == "all"
        library._set_filter("audio")
        assert library.kind_filter == "audio"
        library._set_filter("video")
        assert library.kind_filter == "video"
        library._set_filter("all")
        root.go("settings")

    def stage_settings():
        settings = root.sm.get_screen("settings")
        assert root.sm.current == "settings"
        app.set_theme("light")
        assert app.palette.mode == "light"
        assert app.db.get_setting("theme", "") == "light"
        settings.refresh()
        app.set_theme("dark")
        assert app.palette.mode == "dark"
        assert app.db.get_setting("theme", "") == "dark"
        settings._open_storage_dialog()
        state["theme"] = app.palette.mode

    def stage_storage_and_error():
        settings = root.sm.get_screen("settings")
        dialog = getattr(settings, "_dialog", None)
        assert dialog is not None
        try:
            dialog.dismiss()
        except Exception:
            pass
        custom = os.path.join(WORK, "custom_media")
        ok, message = app.change_storage_dir(custom)
        assert ok, message
        assert os.path.realpath(app.storage.download_dir) == os.path.realpath(custom)
        assert app.db.get_setting("download_dir", "") == os.path.realpath(custom)
        settings.refresh()
        state["storage_dir"] = app.storage.download_dir
        root.go(
            "analysis",
            url="https://www.youtube.com/watch?v=error",
            platform="youtube",
        )

    def stage_error():
        analysis = root.sm.get_screen("analysis")
        assert not analysis.loading
        assert analysis.error_code == "drm"
        assert "DRM" in analysis.error_message
        assert root.nav.height == 0 and root.nav.opacity == 0.0
        state["error_code"] = analysis.error_code
        root.go("downloads")
        assert root.nav.height == dp(62) and root.nav.opacity == 1.0
        finish_ok(**state)

    return [
        (stage_screens, lambda: not root.sm.get_screen("analysis").loading and root.sm.get_screen("analysis").info is not None, "analyse succès"),
        (stage_analysis_ready, lambda: any(refs.get("status_value") == "completed" for refs in root.sm.get_screen("downloads")._cards.values()), "téléchargement terminé"),
        (stage_download_done, None, "écran téléchargements"),
        (stage_library, None, "bibliothèque"),
        (stage_settings, lambda: getattr(root.sm.get_screen("settings"), "_dialog", None) is not None, "dialogue stockage"),
        (stage_storage_and_error, lambda: not root.sm.get_screen("analysis").loading and root.sm.get_screen("analysis").error_code == "drm", "erreur analyse"),
        (stage_error, None, "fin"),
    ]


def start(dt=None):
    todo = stages()
    pos = {"i": 0}

    def run(_dt=None):
        try:
            if pos["i"] >= len(todo):
                return
            action, predicate, label = todo[pos["i"]]
            pos["i"] += 1
            action()
            if predicate is not None:
                wait_for(
                    predicate,
                    lambda: Clock.schedule_once(run, 0.12),
                    label,
                )
            else:
                Clock.schedule_once(run, 0.22)
        except Exception as exc:
            fail(exc)

    Clock.schedule_once(run, 0.5)


Clock.schedule_once(start, 0.5)
def global_timeout(_dt):
    if result["status"] != "ok":
        fail(TimeoutError("timeout global"))
        Clock.schedule_once(lambda _d: app.stop(), 0.05)


Clock.schedule_once(global_timeout, 75.0)

app.run()
