"""Accès optionnel aux API Android (stockage, MediaStore, intents).

Toutes les fonctions sont sûres hors Android : elles renvoient un échec
explicite au lieu de lever une exception. Aucune fonction ne contourne les
protections de l'appareil.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import webbrowser
from typing import Optional

_VIDEO_EXTS = ("mp4", "webm", "mkv", "mov", "m4v", "3gp", "avi")
_AUDIO_EXTS = ("m4a", "mp3", "opus", "ogg", "oga", "aac", "wav", "flac", "weba")

_MIME_MAP = {
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
    "mov": "video/quicktime",
    "3gp": "video/3gpp",
    "avi": "video/x-msvideo",
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "opus": "audio/ogg",
    "ogg": "audio/ogg",
    "oga": "audio/ogg",
    "aac": "audio/aac",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "weba": "audio/webm",
}

_SDK_CACHE: Optional[int] = None


def is_android() -> bool:
    return bool(
        os.environ.get("ANDROID_ARGUMENT")
        or os.environ.get("ANDROID_BOOTLOGO")
        or os.environ.get("P4A_BOOTSTRAP")
    )


def sdk_int() -> int:
    global _SDK_CACHE
    if _SDK_CACHE is not None:
        return _SDK_CACHE
    if not is_android():
        _SDK_CACHE = 0
        return 0
    try:
        from jnius import autoclass

        version = autoclass("android.os.Build$VERSION")
        _SDK_CACHE = int(version.SDK_INT)
    except Exception:
        _SDK_CACHE = 0
    return _SDK_CACHE


def android_context():
    """Retourne l'activité PythonActivity ou None hors Android."""
    if not is_android():
        return None
    try:
        from jnius import autoclass

        return autoclass("org.kivy.android.PythonActivity").mActivity
    except Exception:
        return None


def app_external_files_dir() -> Optional[str]:
    ctx = android_context()
    if ctx is None:
        return None
    try:
        external = ctx.getExternalFilesDir(None)
        if external is None:
            return None
        return external.getAbsolutePath()
    except Exception:
        return None


def app_files_dir() -> Optional[str]:
    ctx = android_context()
    if ctx is None:
        return None
    try:
        internal = ctx.getFilesDir()
        if internal is None:
            return None
        return internal.getAbsolutePath()
    except Exception:
        return None


def mime_for_path(path: str) -> str:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in _MIME_MAP:
        return _MIME_MAP[ext]
    import mimetypes

    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def kind_for_path(path: str) -> str:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in _AUDIO_EXTS:
        return "audio"
    return "video"


def open_url(url: str) -> tuple[bool, str]:
    """Ouvre un lien http(s) dans le navigateur ou l'application officielle."""
    if not isinstance(url, str) or not url.lower().startswith(("http://", "https://")):
        return False, "Lien non valide."
    if is_android():
        try:
            from jnius import autoclass

            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            ctx = android_context()
            if ctx is None:
                return False, "Application Android indisponible."
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            ctx.startActivity(intent)
            return True, ""
        except Exception:
            return False, "Impossible d'ouvrir le navigateur sur cet appareil."

    try:
        opened = webbrowser.open(url)
    except Exception:
        opened = False
    if not opened:
        return False, "Impossible d'ouvrir le navigateur sur cet appareil."
    return True, ""


def _open_desktop(path: str) -> tuple[bool, str]:
    try:
        if sys.platform.startswith("darwin"):
            subprocess.Popen(
                ["open", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True, ""
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
            return True, ""
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen(
                [opener, path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True, ""
    except Exception:
        pass
    return False, "Aucune application de lecture n'est disponible sur cet appareil."


# ---------------------------------------------------------------------------
# MediaStore (Android)
# ---------------------------------------------------------------------------

def _collection_and_relative(kind: str, sdk: int) -> tuple[str, str]:
    """Retourne (type de collection, chemin relatif public)."""
    if kind == "audio":
        return "audio", "Music/MediaX"
    if kind == "video":
        return "video", "Movies/MediaX"
    return "download", "Download/MediaX"


def _collection_uri(collection: str, sdk: int):
    from jnius import autoclass

    MediaStore = autoclass("android.provider.MediaStore")
    if sdk < 29:
        return MediaStore.Files.getContentUri("external")
    if collection == "video":
        return MediaStore.Video.Media.EXTERNAL_CONTENT_URI
    if collection == "audio":
        return MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
    return MediaStore.Downloads.EXTERNAL_CONTENT_URI


def _find_existing_uri(resolver, uri, display_name: str, relative: str):
    cursor = None
    try:
        selection = "_display_name=? AND relative_path=?"
        cursor = resolver.query(uri, ["_id"], selection, [display_name, relative], None)
        if cursor is not None and cursor.moveToFirst():
            column = cursor.getColumnIndex("_id")
            row_id = cursor.getLong(column) if column >= 0 else cursor.getLong(0)
            from jnius import autoclass

            ContentUris = autoclass("android.content.ContentUris")
            return ContentUris.withAppendedId(uri, row_id)
    except Exception:
        return None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
    return None


def _export_to_mediastore(path: str) -> tuple[bool, object, str]:
    """Copie le fichier dans une collection publique et retourne son URI.

    Sur Android 10+ (API 29+), MediaStore permet d'ajouter le fichier dans
    Movies/MediaX, Music/MediaX ou Download/MediaX sans permission dangereuse.
    Sur les versions antérieures, la copie se fait dans le dossier public via
    WRITE_EXTERNAL_STORAGE. Renvoie (ok, uri, message).
    """
    if not is_android():
        return False, None, "Fonction disponible uniquement sur Android."
    if not os.path.isfile(path):
        return False, None, "Fichier introuvable."

    try:
        from jnius import autoclass

        ctx = android_context()
        if ctx is None:
            return False, None, "Application Android indisponible."
        sdk = sdk_int()
        resolver = ctx.getContentResolver()
        display_name = os.path.basename(path)
        mime = mime_for_path(path)
        kind = kind_for_path(path)
        collection, relative = _collection_and_relative(kind, sdk)
        uri = _collection_uri(collection, sdk)

        if sdk >= 29:
            existing = _find_existing_uri(resolver, uri, display_name, relative)
            if existing is not None:
                return True, existing, ""

            ContentValues = autoclass("android.content.ContentValues")
            values = ContentValues()
            values.put("_display_name", display_name)
            values.put("mime_type", mime)
            values.put("relative_path", relative)
            new_uri = resolver.insert(uri, values)
            if new_uri is None:
                return False, None, "L'enregistrement dans le stockage public a été refusé."
            stream = None
            try:
                stream = resolver.openOutputStream(new_uri)
                if stream is None:
                    raise IOError("Flux de sortie indisponible")
                total = 0
                with open(path, "rb") as source:
                    while True:
                        chunk = source.read(256 * 1024)
                        if not chunk:
                            break
                        stream.write(chunk)
                        total += len(chunk)
                stream.flush()
                if total <= 0:
                    raise IOError("Copie vide")
                return True, new_uri, ""
            except Exception as exc:
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
                try:
                    resolver.delete(new_uri, None, None)
                except Exception:
                    pass
                return (
                    False,
                    None,
                    "Impossible de copier le fichier vers le stockage public : "
                    f"{exc}",
                )

        # Android 9 et inférieur : copie directe dans le dossier public.
        Environment = autoclass("android.os.Environment")
        base = Environment.getExternalStoragePublicDirectory(
            Environment.DIRECTORY_MUSIC
            if kind == "audio"
            else Environment.DIRECTORY_MOVIES
            if kind == "video"
            else Environment.DIRECTORY_DOWNLOADS
        ).getAbsolutePath()
        target_dir = os.path.join(base, "MediaX")
        try:
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, display_name)
            if not (os.path.isfile(target) and os.path.getsize(target) == os.path.getsize(path)):
                shutil.copy2(path, target)
        except Exception as exc:
            return False, None, f"Impossible d'écrire dans le stockage public : {exc}"

        try:
            MediaScannerConnection = autoclass("android.media.MediaScannerConnection")
            MediaScannerConnection.scanFile(ctx, [target], [mime], None)
        except Exception:
            pass

        try:
            MediaStore = autoclass("android.provider.MediaStore")
            files_uri = MediaStore.Files.getContentUri("external")
            cursor = resolver.query(
                files_uri, ["_id"], "_data=?", [target], None
            )
            if cursor is not None:
                try:
                    if cursor.moveToFirst():
                        column = cursor.getColumnIndex("_id")
                        row_id = cursor.getLong(column) if column >= 0 else cursor.getLong(0)
                        ContentUris = autoclass("android.content.ContentUris")
                        return True, ContentUris.withAppendedId(files_uri, row_id), ""
                finally:
                    cursor.close()
        except Exception:
            pass
        return False, None, "Le fichier a été copié mais n'a pas pu être indexé par Android."
    except Exception as exc:
        return False, None, f"Stockage public indisponible : {exc}"


def _view_or_share_uri(uri, mime: str, share: bool) -> tuple[bool, str]:
    try:
        from jnius import autoclass

        ctx = android_context()
        if ctx is None:
            return False, "Application Android indisponible."
        Intent = autoclass("android.content.Intent")
        if share:
            intent = Intent(Intent.ACTION_SEND)
            intent.setType(mime)
            intent.putExtra(Intent.EXTRA_STREAM, uri)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            chooser = Intent.createChooser(intent, "Partager via")
            ctx.startActivity(chooser)
            return True, ""
        intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, mime)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(intent)
        return True, ""
    except Exception:
        if share:
            return False, "Aucune application de partage n'a pu être ouverte."
        return False, "Aucune application de lecture n'a pu lire ce fichier."


def open_file(path: str) -> tuple[bool, str]:
    """Ouvre un média local avec le lecteur du système."""
    if not os.path.isfile(path):
        return False, "Fichier introuvable. Il a peut-être été supprimé ou déplacé."
    if not is_android():
        return _open_desktop(path)
    ok, uri, message = _export_to_mediastore(path)
    if not ok:
        return False, message
    return _view_or_share_uri(uri, mime_for_path(path), share=False)


def share_file(path: str) -> tuple[bool, str]:
    """Partage un média local via la feuille de partage Android."""
    if not os.path.isfile(path):
        return False, "Fichier introuvable. Il a peut-être été supprimé ou déplacé."
    if not is_android():
        return False, "Le partage natif est disponible uniquement sur Android."
    ok, uri, message = _export_to_mediastore(path)
    if not ok:
        return False, message
    return _view_or_share_uri(uri, mime_for_path(path), share=True)


def delete_exported_copy(filename: str, kind: str) -> None:
    """Supprime au mieux la copie publique créée par MediaStore."""
    if not is_android() or not filename:
        return
    try:
        from jnius import autoclass

        ctx = android_context()
        if ctx is None:
            return
        sdk = sdk_int()
        resolver = ctx.getContentResolver()
        collection, relative = _collection_and_relative(kind, sdk)
        if sdk >= 29:
            uri = _collection_uri(collection, sdk)
            resolver.delete(
                uri,
                "_display_name=? AND relative_path=?",
                [filename, relative],
            )
        else:
            # Sur Android 9 et inférieur, on retrouve l'entrée par son chemin.
            MediaStore = autoclass("android.provider.MediaStore")
            files_uri = MediaStore.Files.getContentUri("external")
            cursor = resolver.query(
                files_uri, ["_data"], "_display_name=?", [filename], None
            )
            data_paths = []
            if cursor is not None:
                try:
                    column = cursor.getColumnIndex("_data")
                    while cursor.moveToNext():
                        if column >= 0:
                            data_paths.append(cursor.getString(column))
                finally:
                    cursor.close()
            for data_path in data_paths:
                if data_path and "MediaX" in data_path:
                    try:
                        os.remove(data_path)
                    except OSError:
                        pass
                    try:
                        resolver.delete(files_uri, "_data=?", [data_path])
                    except Exception:
                        pass
    except Exception:
        pass


def scan_file(path: str) -> None:
    """Demande à Android d'indexer un fichier (utile sur Android <= 9)."""
    if not is_android():
        return
    try:
        from jnius import autoclass

        ctx = android_context()
        if ctx is None:
            return
        MediaScannerConnection = autoclass("android.media.MediaScannerConnection")
        MediaScannerConnection.scanFile(ctx, [path], [mime_for_path(path)], None)
    except Exception:
        pass


def current_time() -> float:
    return time.time()
