"""Gestion des téléchargements en arrière-plan via yt-dlp."""

from __future__ import annotations

import errno
import logging
import os
import threading
import time
import uuid
from dataclasses import replace
from typing import Callable, Optional

from .errors import DownloadCancelled, classify_exception
from .models import DownloadTask, LibraryItem, MediaFormat, MediaInfo
from .utils import format_bytes

try:  # pragma: no cover
    import yt_dlp
except Exception:  # pragma: no cover
    yt_dlp = None

LOGGER = logging.getLogger(__name__)


class _SilentLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass

    def critical(self, msg):
        pass


def _is_inside(path: str, directory: str) -> bool:
    try:
        target = os.path.realpath(os.path.abspath(path))
        root = os.path.realpath(os.path.abspath(directory))
        return os.path.commonpath([root, target]) == root
    except (OSError, ValueError):
        return False


def _default_ydl_factory(options: dict):
    if yt_dlp is None:
        raise RuntimeError("Le moteur de téléchargement n'est pas disponible.")
    return yt_dlp.YoutubeDL(options)


def _download_options(task: DownloadTask, download_dir: str, hook) -> dict:
    return {
        "format": task.format_id,
        "outtmpl": {
            "default": os.path.join(
                download_dir, "%(title).80B [%(id)s].%(ext)s"
            )
        },
        "noplaylist": True,
        "playlist_items": "1",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _SilentLogger(),
        "progress_hooks": [hook],
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "continuedl": True,
        "overwrites": False,
        "windowsfilenames": False,
        "restrictfilenames": False,
        "geo_bypass": False,
        "nocheckcertificate": False,
        "consoletitle": False,
    }


class DownloadManager:
    """File de téléchargement limitée en concurrence (2 par défaut).

    Toutes les opérations réseau s'exécutent dans des threads dédiés ; les
    écouteurs sont notifiés avec des instantanés immuables de DownloadTask.
    """

    def __init__(
        self,
        storage,
        database,
        max_concurrent: int = 2,
        ydl_factory: Optional[Callable[[dict], object]] = None,
    ):
        self.storage = storage
        self.db = database
        self._sem = threading.BoundedSemaphore(max(1, int(max_concurrent)))
        self._lock = threading.RLock()
        self._tasks: dict[str, DownloadTask] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._listeners: list[Callable[[str, object], None]] = []
        self._shutting_down = False
        self._ydl_factory = ydl_factory

    # -------------------------------------------------------------- listeners
    def add_listener(self, callback: Callable[[str, object], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str, object], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def _emit(self, event: str, payload) -> None:
        if self._shutting_down and event != "removed":
            return
        with self._lock:
            listeners = list(self._listeners)
        for callback in listeners:
            try:
                callback(event, payload)
            except Exception:
                LOGGER.exception("Erreur d'un écouteur de téléchargement")

    def notify_library_changed(self) -> None:
        self._emit("library_changed", None)

    # ---------------------------------------------------------------- recovery
    def recover_interrupted(self) -> int:
        """Marque comme interrompues les tâches actives d'une session passée."""
        return self.db.mark_interrupted_downloads()

    # ------------------------------------------------------------------- query
    def list_tasks(self, limit: int = 100) -> list[DownloadTask]:
        return self.db.list_downloads(limit=limit)

    def get_task(self, task_id: str) -> Optional[DownloadTask]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is not None:
                return replace(task)
        return self.db.get_download(task_id)

    # ------------------------------------------------------------------ actions
    def start_download(
        self,
        url: str,
        platform: str,
        info: MediaInfo,
        fmt: MediaFormat,
    ) -> DownloadTask:
        now = time.time()
        task_id = uuid.uuid4().hex[:12]
        task = DownloadTask(
            id=task_id,
            url=url,
            platform=platform,
            title=info.title or "Contenu sans titre",
            format_id=fmt.format_id,
            format_label=fmt.label,
            kind=fmt.kind if fmt.kind in ("video", "audio") else "video",
            ext=fmt.ext or "",
            status="queued",
            progress=0.0,
            downloaded_bytes=0,
            total_bytes=int(fmt.size_estimate or 0),
            speed=0.0,
            eta=None,
            duration=int(info.duration) if info.duration else None,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._tasks[task_id] = task
            snapshot = replace(task)
        self.db.save_download(snapshot)
        self._emit("update", snapshot)
        self._launch(task_id)
        return snapshot

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            event = self._cancel_events.get(task_id)
        if event is None:
            return False
        event.set()
        return True

    def retry(self, task_id: str) -> bool:
        with self._lock:
            if task_id in self._cancel_events:
                return False
        previous = self.db.get_download(task_id)
        if previous is None or previous.status not in (
            "error",
            "canceled",
            "interrupted",
        ):
            return False
        now = time.time()
        task = replace(
            previous,
            status="queued",
            progress=0.0,
            downloaded_bytes=0,
            speed=0.0,
            eta=None,
            filepath="",
            error="",
            updated_at=now,
        )
        with self._lock:
            if task_id in self._cancel_events:
                return False
            self._tasks[task_id] = task
            snapshot = replace(task)
        self.db.save_download(snapshot)
        self._emit("update", snapshot)
        self._launch(task_id)
        return True

    def remove_task(self, task_id: str) -> tuple[bool, str]:
        with self._lock:
            if task_id in self._cancel_events:
                return (
                    False,
                    "Ce téléchargement est encore actif. Annulez-le d'abord.",
                )
        task = self.db.get_download(task_id)
        if task is None:
            return False, "Entrée introuvable."
        if task.is_active:
            return False, "Ce téléchargement est encore actif."
        self.db.delete_download(task_id)
        with self._lock:
            self._tasks.pop(task_id, None)
        self._emit("removed", task_id)
        if task.status == "completed":
            return True, "Entrée retirée de l'historique. Le fichier reste dans la bibliothèque."
        return True, "Entrée retirée de l'historique."

    def shutdown(self, timeout: float = 0.5) -> None:
        """Demande l'arrêt des téléchargements actifs (fermeture de l'app)."""
        with self._lock:
            self._shutting_down = True
            events = list(self._cancel_events.values())
            threads = list(self._threads.values())
        for event in events:
            event.set()
        deadline = time.time() + max(0.0, timeout)
        for thread in threads:
            remaining = max(0.0, deadline - time.time())
            if remaining <= 0:
                break
            try:
                thread.join(timeout=remaining)
            except RuntimeError:
                pass

    # ---------------------------------------------------------------- internals
    def _launch(self, task_id: str) -> None:
        event = threading.Event()
        with self._lock:
            self._cancel_events[task_id] = event
            thread = threading.Thread(
                target=self._run,
                args=(task_id, event),
                name=f"mediax-dl-{task_id[:6]}",
                daemon=True,
            )
            self._threads[task_id] = thread
        thread.start()

    def _set_task(self, task_id: str, *, emit: bool = True, persist: bool = True, **fields):
        snapshot = None
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            for key, value in fields.items():
                if hasattr(task, key):
                    setattr(task, key, value)
            task.updated_at = time.time()
            snapshot = replace(task)
        if self._shutting_down:
            return snapshot
        if persist:
            try:
                self.db.save_download(snapshot)
            except Exception:
                LOGGER.exception("Échec d'enregistrement de la tâche %s", task_id)
        if emit:
            self._emit("update", snapshot)
        return snapshot

    def _fail(self, task_id: str, message: str) -> None:
        snapshot = self._set_task(
            task_id,
            persist=True,
            emit=False,
            status="error",
            speed=0.0,
            eta=None,
            error=message,
        )
        if snapshot is not None:
            self._emit("update", snapshot)

    def _mark_canceled(self, task_id: str) -> None:
        snapshot = self._set_task(
            task_id,
            persist=True,
            emit=False,
            status="canceled",
            speed=0.0,
            eta=None,
            error="",
        )
        if snapshot is not None:
            self._emit("update", snapshot)

    def _cleanup_partial(self, state: dict, initial_files, download_dir: str) -> None:
        filename = state.get("last_filename") or ""
        if not filename:
            return
        for suffix in (".part", ".ytdl"):
            partial = filename + suffix
            if _is_inside(partial, download_dir) and os.path.isfile(partial):
                try:
                    os.remove(partial)
                except OSError:
                    pass
        if (
            initial_files is not None
            and _is_inside(filename, download_dir)
            and os.path.isfile(filename)
            and os.path.basename(filename) not in initial_files
        ):
            try:
                os.remove(filename)
            except OSError:
                pass

    def _find_downloaded_path(
        self, info, ydl, last_filename: str, download_dir: str
    ) -> Optional[str]:
        candidates: list[str] = []
        if isinstance(info, dict):
            requested = info.get("requested_downloads")
            if isinstance(requested, list):
                for entry in requested:
                    if isinstance(entry, dict):
                        path = entry.get("filepath") or entry.get("_filename")
                        if path:
                            candidates.append(str(path))
            for key in ("filepath", "_filename"):
                if info.get(key):
                    candidates.append(str(info[key]))
        if isinstance(info, dict) and hasattr(ydl, "prepare_filename"):
            try:
                prepared = ydl.prepare_filename(info)
                if prepared:
                    candidates.append(str(prepared))
            except Exception:
                pass
        if last_filename:
            candidates.append(last_filename)
        for candidate in candidates:
            if (
                candidate
                and os.path.isfile(candidate)
                and _is_inside(candidate, download_dir)
            ):
                return os.path.abspath(candidate)
        return None

    def _friendly_download_error(self, exc: BaseException) -> str:
        if isinstance(exc, OSError):
            if exc.errno == errno.ENOSPC:
                return "Espace de stockage insuffisant pour terminer le téléchargement."
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                return (
                    "Impossible d'écrire dans le dossier de stockage. Vérifiez "
                    "les permissions ou choisissez un autre dossier dans les "
                    "paramètres."
                )
        lower = str(exc).lower()
        if "no space left" in lower:
            return "Espace de stockage insuffisant pour terminer le téléchargement."
        if "permission denied" in lower or "read-only file system" in lower:
            return (
                "Impossible d'écrire dans le dossier de stockage. Vérifiez les "
                "permissions ou choisissez un autre dossier dans les paramètres."
            )
        code, message = classify_exception(exc)
        if code == "network":
            return (
                "Connexion interrompue pendant le téléchargement. Vérifiez "
                "votre connexion puis réessayez."
            )
        if code == "unknown":
            return (
                "Le téléchargement a échoué. Vérifiez votre connexion puis "
                "réessayez."
            )
        return message

    def _run(self, task_id: str, cancel_event: threading.Event) -> None:
        acquired = False
        state: dict = {
            "last_filename": "",
            "last_emit": 0.0,
            "last_persist": 0.0,
            "speed": 0.0,
            "eta": None,
            "downloaded": 0,
            "total": 0,
        }
        initial_files = None
        download_dir = ""

        try:
            # File d'attente : le sémaphore limite le nombre de tâches actives.
            while True:
                if cancel_event.is_set():
                    self._mark_canceled(task_id)
                    return
                if self._shutting_down:
                    return
                if self._sem.acquire(timeout=0.2):
                    acquired = True
                    break

            with self._lock:
                task = self._tasks.get(task_id)
                if task is None:
                    return
                task_copy = replace(task)
            if cancel_event.is_set() or self._shutting_down:
                if cancel_event.is_set():
                    self._mark_canceled(task_id)
                return

            download_dir = self.storage.download_dir
            ok, message = self.storage.ensure_dir(download_dir)
            if not ok:
                self._fail(task_id, message)
                return

            if task_copy.total_bytes > 0:
                ok, message = self.storage.check_free_space(task_copy.total_bytes)
                if not ok:
                    self._fail(task_id, message)
                    return

            try:
                initial_files = set(os.listdir(download_dir))
            except OSError:
                initial_files = None

            self._set_task(
                task_id,
                emit=True,
                persist=True,
                status="downloading",
                progress=0.0,
                downloaded_bytes=0,
                speed=0.0,
                eta=None,
                error="",
                filepath="",
            )

            def progress_hook(data: dict) -> None:
                if cancel_event.is_set():
                    raise DownloadCancelled()
                now = time.time()
                filename = data.get("filename")
                if filename:
                    state["last_filename"] = str(filename)
                status = data.get("status")
                if status == "downloading":
                    downloaded = int(data.get("downloaded_bytes") or 0)
                    total = int(
                        data.get("total_bytes")
                        or data.get("total_bytes_estimate")
                        or state["total"]
                        or 0
                    )
                    state["downloaded"] = downloaded
                    state["total"] = total
                    speed_value = data.get("speed")
                    state["speed"] = float(speed_value) if speed_value else 0.0
                    eta_value = data.get("eta")
                    state["eta"] = (
                        int(eta_value) if isinstance(eta_value, (int, float)) else None
                    )
                    percent = (
                        min(99.0, max(0.0, downloaded / total * 100.0))
                        if total > 0
                        else 0.0
                    )
                    if now - state["last_emit"] >= 0.25 or (
                        total > 0 and downloaded >= total
                    ):
                        state["last_emit"] = now
                        if total > 0:
                            state["last_persist"] = now
                            self._set_task(
                                task_id,
                                emit=True,
                                persist=True,
                                downloaded_bytes=downloaded,
                                total_bytes=total,
                                progress=percent,
                                speed=state["speed"],
                                eta=state["eta"],
                            )
                        else:
                            self._set_task(
                                task_id,
                                emit=True,
                                persist=False,
                                downloaded_bytes=downloaded,
                                progress=0.0,
                                speed=state["speed"],
                                eta=state["eta"],
                            )
                    elif now - state["last_persist"] >= 1.0:
                        state["last_persist"] = now
                        self._set_task(
                            task_id,
                            emit=False,
                            persist=True,
                            downloaded_bytes=downloaded,
                            total_bytes=total,
                            progress=percent,
                            speed=state["speed"],
                            eta=state["eta"],
                        )
                elif status == "finished":
                    finished_downloaded = int(
                        data.get("downloaded_bytes") or state["downloaded"] or 0
                    )
                    finished_total = int(
                        data.get("total_bytes") or state["total"] or 0
                    )
                    self._set_task(
                        task_id,
                        emit=True,
                        persist=False,
                        progress=99.0,
                        downloaded_bytes=finished_downloaded,
                        total_bytes=finished_total,
                        eta=None,
                    )

            options = _download_options(task_copy, download_dir, progress_hook)
            factory = self._ydl_factory or _default_ydl_factory
            ydl = factory(options)
            with ydl:
                info = ydl.extract_info(task_copy.url, download=True)

            if cancel_event.is_set():
                raise DownloadCancelled()
            if self._shutting_down:
                return

            filepath = self._find_downloaded_path(
                info, ydl, state.get("last_filename", ""), download_dir
            )
            if filepath is None:
                self._cleanup_partial(state, initial_files, download_dir)
                self._fail(
                    task_id,
                    "Le fichier téléchargé est introuvable après l'opération.",
                )
                return

            try:
                size = os.path.getsize(filepath)
            except OSError:
                size = 0
            if size <= 0:
                self._cleanup_partial(state, initial_files, download_dir)
                self._fail(
                    task_id, "Le fichier téléchargé est vide ou corrompu."
                )
                return

            final_ext = (
                os.path.splitext(filepath)[1].lower().lstrip(".") or task_copy.ext
            )
            completed = self._set_task(
                task_id,
                emit=False,
                persist=False,
                status="completed",
                progress=100.0,
                downloaded_bytes=size,
                total_bytes=size,
                speed=0.0,
                eta=None,
                filepath=filepath,
                error="",
                ext=final_ext,
            )
            if completed is None or self._shutting_down:
                return
            item = LibraryItem(
                title=completed.title or "Contenu sans titre",
                platform=completed.platform,
                filepath=filepath,
                kind=completed.kind,
                ext=final_ext,
                size=size,
                duration=completed.duration,
                format_label=completed.format_label,
                download_id=completed.id,
                created_at=time.time(),
            )
            try:
                self.db.save_download(completed)
                self.db.save_library_item(item)
            except Exception:
                LOGGER.exception("Échec d'enregistrement du téléchargement terminé")
                self._fail(
                    task_id,
                    "Le fichier a été téléchargé mais n'a pas pu être enregistré "
                    "dans la bibliothèque.",
                )
                return
            self.storage.scan_file(filepath)
            self._emit("update", completed)
            self._emit("library_changed", completed.id)

        except DownloadCancelled:
            if not self._shutting_down:
                self._cleanup_partial(state, initial_files, download_dir)
                self._mark_canceled(task_id)
        except Exception as exc:
            if not self._shutting_down:
                LOGGER.info("Téléchargement %s en échec : %s", task_id, exc)
                self._cleanup_partial(state, initial_files, download_dir)
                self._fail(task_id, self._friendly_download_error(exc))
        finally:
            if acquired:
                self._sem.release()
            with self._lock:
                self._cancel_events.pop(task_id, None)
                self._threads.pop(task_id, None)
                self._tasks.pop(task_id, None)
