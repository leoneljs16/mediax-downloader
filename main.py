"""MediaX Downloader : application Android/desktop Kivy + KivyMD."""

from __future__ import annotations

import os
import logging

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from kivymd.app import MDApp

from core import android_utils, media_analyzer, permissions
from core.download_manager import DownloadManager
from core.media_analyzer import AnalysisError, analyze_url
from core.models import MediaInfo
from core.storage import StorageManager
from database.database import Database
from screens.root import RootWidget
from ui.components import show_snackbar
from ui.palette import Palette

LOGGER = logging.getLogger(__name__)


class MediaXApp(MDApp):
    title = "MediaX Downloader"
    version = "1.0.0"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.palette = None
        self.db = None
        self.storage = None
        self.dm = None
        self.root_widget = None
        self._stopping = False
        self._active_snackbar = None

    # ------------------------------------------------------------ cycle de vie
    def build(self):
        data_dir = os.environ.get("MEDIAX_DATA_DIR", "").strip()
        if not data_dir:
            data_dir = self.user_data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.db = Database(os.path.join(data_dir, "mediax.db"))
        self.storage = StorageManager(self.db)
        self.dm = DownloadManager(self.storage, self.db)
        self.dm.add_listener(self._on_manager_event)
        try:
            self.dm.recover_interrupted()
        except Exception:
            LOGGER.exception("Impossible de marquer les téléchargements interrompus")

        theme = self.db.get_setting("theme", "dark")
        self.palette = Palette("light" if theme == "light" else "dark")
        self.root_widget = RootWidget(palette=self.palette)
        return self.root_widget

    def on_start(self):
        if not android_utils.is_android() and os.environ.get("MEDIAX_NO_RESIZE") != "1":
            try:
                Window.size = (int(dp(420)), int(dp(900)))
            except Exception:
                pass
        try:
            permissions.request_runtime_permissions(self._on_permissions_result)
        except Exception:
            LOGGER.exception("Demande de permissions impossible")

    def _on_permissions_result(self, granted: bool, message: str):
        if granted or not message:
            return

        def _notify(_dt):
            self.toast(message)

        try:
            Clock.schedule_once(_notify, 0)
        except Exception:
            pass

    def on_stop(self):
        self._stopping = True
        try:
            if self.dm is not None:
                self.dm.shutdown(timeout=0.5)
        except Exception:
            pass
        try:
            if self.db is not None:
                self.db.close()
        except Exception:
            pass

    # --------------------------------------------------------------- analyse
    def analyze_url(self, url: str, platform_key: str = "") -> MediaInfo:
        return analyze_url(url, platform_key=platform_key)

    def start_download(self, url, platform_key, info: MediaInfo, fmt):
        try:
            return self.dm.start_download(url, platform_key, info, fmt)
        except Exception:
            LOGGER.exception("Échec du démarrage du téléchargement")
            return None

    # -------------------------------------------------------------- événements
    def _on_manager_event(self, event: str, payload):
        if self._stopping:
            return

        def _deliver(_dt):
            if self._stopping or self.root_widget is None:
                return
            self.root_widget.handle_download_event(event, payload)

        try:
            Clock.schedule_once(_deliver, 0)
        except Exception:
            pass

    # ----------------------------------------------------------------- thème
    def set_theme(self, mode: str):
        chosen = "light" if mode == "light" else "dark"
        if self.palette is None or self.palette.mode == chosen:
            return
        try:
            self.db.set_setting("theme", chosen)
        except Exception:
            LOGGER.exception("Impossible d'enregistrer le thème")
        self.palette.set_mode(chosen)
        if self.root_widget is not None:
            self.root_widget.on_theme_changed()

    # ------------------------------------------------------------- actions UI
    def toast(self, message: str, duration: float = 2.8):
        if not message:
            return
        try:
            screen = self.root_widget.sm.current_screen if self.root_widget else None
            if screen is not None and hasattr(screen, "toast"):
                screen.toast(message, duration=duration)
            else:
                show_snackbar(message, duration=duration, palette=self.palette)
        except Exception:
            LOGGER.exception("Impossible d'afficher le message")

    def open_external_url(self, url: str):
        ok, message = android_utils.open_url(url)
        if not ok and message:
            self.toast(message)
        return ok, message

    def open_path(self, path: str):
        return android_utils.open_file(path)

    def share_path(self, path: str, title: str = ""):
        if not path or not os.path.isfile(path):
            return False, "Fichier introuvable. Il a peut-être été supprimé ou déplacé."
        if android_utils.is_android():
            return android_utils.share_file(path)
        try:
            from kivy.core.clipboard import Clipboard

            Clipboard.copy(path)
        except Exception:
            return False, "Le partage natif est disponible uniquement sur Android."
        return (
            True,
            "Le partage natif est disponible uniquement sur Android. "
            "Le chemin du fichier a été copié dans le presse-papiers.",
        )

    def delete_library_item(self, item):
        if item is None or item.id is None:
            return False, "Média introuvable."
        path = item.filepath
        filename = os.path.basename(path or "")
        kind = item.kind or "video"
        if path and os.path.exists(path):
            if os.path.isdir(path):
                return False, "Impossible de supprimer un dossier."
            ok, message = self.storage.delete_file(path)
            if not ok and os.path.exists(path):
                return False, message or "Impossible de supprimer le fichier."
        try:
            android_utils.delete_exported_copy(filename, kind)
        except Exception:
            pass
        try:
            deleted = self.db.delete_library_item(item.id)
        except Exception:
            LOGGER.exception("Impossible de supprimer l'entrée de la bibliothèque")
            return False, "Impossible de mettre à jour la bibliothèque."
        try:
            self.dm.notify_library_changed()
        except Exception:
            pass
        if deleted:
            return True, "Média supprimé de l'appareil et de la bibliothèque."
        return True, "Média retiré de la bibliothèque."

    def change_storage_dir(self, path: str):
        return self.storage.set_download_dir(path)


if __name__ == "__main__":
    MediaXApp().run()
