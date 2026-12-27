"""Gestion du dossier de stockage des médias et des suppressions sûres."""

from __future__ import annotations

import errno
import json
import os
import shutil
from dataclasses import dataclass
from typing import Callable, Optional

from . import android_utils
from .utils import format_bytes


@dataclass(frozen=True)
class StorageLocation:
    key: str
    label: str
    path: str
    writable: bool


def _normalize(path: str) -> str:
    return os.path.abspath(os.path.expanduser(str(path).strip()))


def _is_filesystem_root(path: str) -> bool:
    normalized = os.path.normpath(path)
    return os.path.dirname(normalized) == normalized


class StorageManager:
    """Choisit, valide et protège le dossier où sont enregistrés les médias."""

    def __init__(
        self,
        database,
        android: Optional[bool] = None,
        candidates: Optional[Callable[[], list[tuple[str, str, str, bool]]]] = None,
    ):
        self.db = database
        self._android = android_utils.is_android() if android is None else bool(android)
        self._candidate_provider = candidates
        self._known_dirs: list[str] = self._load_known_dirs()

        saved = (self.db.get_setting("download_dir", "") or "").strip()
        chosen = ""
        if saved:
            candidate = _normalize(saved)
            if self._is_usable(candidate):
                chosen = candidate
        if not chosen:
            chosen = self.default_dir()
            ok, _ = self.ensure_dir(chosen)
            if not ok:
                chosen = self._fallback_dir()
                self.ensure_dir(chosen)
        self.download_dir = chosen
        self._remember_dir(chosen)
        self.db.set_setting("download_dir", chosen)

    # ------------------------------------------------------------ locations
    def _raw_candidates(self) -> list[tuple[str, str, str, bool]]:
        if self._candidate_provider is not None:
            return list(self._candidate_provider())

        if self._android:
            items: list[tuple[str, str, str, bool]] = []
            external = android_utils.app_external_files_dir()
            if external:
                items.append(
                    (
                        "app_external",
                        "Stockage de l'application (recommandé)",
                        os.path.join(external, "MediaX"),
                        True,
                    )
                )
            internal = android_utils.app_files_dir()
            if internal:
                items.append(
                    (
                        "app_internal",
                        "Stockage interne de l'application",
                        os.path.join(internal, "MediaX"),
                        not items,
                    )
                )
            public = "/storage/emulated/0/Download/MediaX"
            items.append(
                (
                    "public_downloads",
                    "Téléchargements publics (Download/MediaX)",
                    public,
                    False,
                )
            )
            if not items:
                items.append(
                    (
                        "fallback",
                        "Stockage de secours",
                        os.path.join(os.path.expanduser("~"), "MediaX"),
                        True,
                    )
                )
            return items

        home = os.path.expanduser("~")
        downloads = os.path.join(home, "Downloads", "MediaX")
        data_dir = os.path.join(home, ".local", "share", "MediaX")
        return [
            ("downloads", "Dossier Téléchargements (Downloads/MediaX)", downloads, True),
            ("app_data", "Dossier de l'application (données locales)", data_dir, False),
        ]

    def available_locations(self) -> list[StorageLocation]:
        result: list[StorageLocation] = []
        seen = set()
        for key, label, path, _default in self._raw_candidates():
            normalized = _normalize(path)
            if normalized in seen:
                continue
            seen.add(normalized)
            result.append(
                StorageLocation(
                    key=key,
                    label=label,
                    path=normalized,
                    writable=self._is_usable(normalized),
                )
            )
        if self.download_dir not in seen:
            result.append(
                StorageLocation(
                    key="custom",
                    label="Dossier personnalisé",
                    path=self.download_dir,
                    writable=self._is_usable(self.download_dir),
                )
            )
        return result

    def default_dir(self) -> str:
        candidates = self._raw_candidates()
        for _key, _label, path, is_default in candidates:
            if is_default:
                return _normalize(path)
        if candidates:
            return _normalize(candidates[0][2])
        return _normalize(os.path.join(os.path.expanduser("~"), "MediaX"))

    def _fallback_dir(self) -> str:
        candidates = self._raw_candidates()
        for _key, _label, path, _is_default in candidates:
            normalized = _normalize(path)
            if self.ensure_dir(normalized)[0]:
                return normalized
        return _normalize(os.path.join(os.path.expanduser("~"), "MediaX"))

    # ------------------------------------------------------------ validation
    def _write_probe(self, path: str) -> tuple[bool, str]:
        try:
            os.makedirs(path, exist_ok=True)
        except PermissionError:
            return (
                False,
                "Accès refusé au dossier de stockage. Vérifiez les permissions "
                "ou choisissez un autre dossier.",
            )
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                return False, "Espace de stockage insuffisant."
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                return (
                    False,
                    "Impossible d'écrire dans ce dossier de stockage (accès refusé).",
                )
            return False, "Impossible de créer le dossier de stockage."
        if not os.path.isdir(path):
            return False, "Le chemin choisi n'est pas un dossier."
        probe = os.path.join(path, ".mediax_ecriture_test")
        try:
            with open(probe, "wb") as handle:
                handle.write(b"ok")
            os.remove(probe)
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                return False, "Espace de stockage insuffisant."
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                return (
                    False,
                    "Le dossier de stockage n'est pas accessible en écriture.",
                )
            return False, "Impossible d'écrire dans le dossier de stockage."
        return True, ""

    def _is_usable(self, path: str) -> bool:
        if not path or _is_filesystem_root(path):
            return False
        if os.path.exists(path) and not os.path.isdir(path):
            return False
        ok, _ = self._write_probe(path)
        return ok

    def ensure_dir(self, path: Optional[str] = None) -> tuple[bool, str]:
        target = _normalize(path or self.download_dir)
        if _is_filesystem_root(target):
            return False, "Le dossier racine ne peut pas être utilisé."
        return self._write_probe(target)

    def set_download_dir(self, path: str) -> tuple[bool, str]:
        if not path or not str(path).strip():
            return False, "Chemin de dossier invalide."
        target = _normalize(path)
        if _is_filesystem_root(target):
            return False, "Le dossier racine ne peut pas être utilisé."
        if os.path.exists(target) and not os.path.isdir(target):
            return False, "Le chemin choisi correspond à un fichier, pas à un dossier."
        ok, message = self._write_probe(target)
        if not ok:
            return False, message
        self.download_dir = target
        self.db.set_setting("download_dir", target)
        self._remember_dir(target)
        return True, "Dossier de stockage mis à jour."

    # ---------------------------------------------------------------- tracking
    def _load_known_dirs(self) -> list[str]:
        raw = self.db.get_setting("known_dirs", "")
        if not raw:
            return []
        try:
            values = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if not isinstance(values, list):
            return []
        return [_normalize(v) for v in values if isinstance(v, str) and v.strip()]

    def _save_known_dirs(self) -> None:
        self.db.set_setting("known_dirs", json.dumps(self._known_dirs))

    def _remember_dir(self, path: str) -> None:
        normalized = _normalize(path)
        if normalized not in self._known_dirs:
            self._known_dirs.append(normalized)
            self._save_known_dirs()

    def is_path_allowed(self, path: str) -> bool:
        if not path:
            return False
        try:
            target = os.path.realpath(_normalize(path))
            roots = list(self._known_dirs) + [self.download_dir]
            roots += [path for _k, _l, path, _d in self._raw_candidates()]
        except (OSError, ValueError):
            return False
        for root in roots:
            try:
                real_root = os.path.realpath(_normalize(root))
                if os.path.commonpath([real_root, target]) == real_root:
                    return True
            except ValueError:
                continue
        return False

    def is_inside_download_dir(self, path: str) -> bool:
        try:
            target = os.path.realpath(os.path.abspath(path))
            root = os.path.realpath(self.download_dir)
            return os.path.commonpath([root, target]) == root
        except (OSError, ValueError):
            return False

    # ----------------------------------------------------------- file actions
    def delete_file(self, path: str) -> tuple[bool, str]:
        if not path:
            return False, "Chemin de fichier manquant."
        if not self.is_path_allowed(path):
            return (
                False,
                "Suppression refusée : ce fichier n'appartient pas au dossier MediaX.",
            )
        if not os.path.lexists(path):
            return True, ""
        if os.path.isdir(path) and not os.path.islink(path):
            return False, "Suppression refusée : il s'agit d'un dossier."
        try:
            os.remove(path)
        except FileNotFoundError:
            return True, ""
        except PermissionError:
            return False, "Suppression impossible : accès refusé au fichier."
        except OSError:
            return False, "Suppression impossible : le fichier est peut-être utilisé."
        return True, ""

    def scan_file(self, path: str) -> None:
        android_utils.scan_file(path)

    # ------------------------------------------------------------------ space
    def disk_stats(self) -> tuple[Optional[int], Optional[int], Optional[int]]:
        """Retourne (total, utilisé, libre) en octets pour le dossier courant."""
        try:
            usage = shutil.disk_usage(self.download_dir)
            return int(usage.total), int(usage.used), int(usage.free)
        except OSError:
            return None, None, None

    def free_space(self) -> Optional[int]:
        return self.disk_stats()[2]

    def check_free_space(self, required_bytes: int) -> tuple[bool, str]:
        if not required_bytes or required_bytes <= 0:
            return True, ""
        free = self.free_space()
        if free is None:
            return True, ""
        margin = 5 * 1024 * 1024
        if free - margin < required_bytes:
            return (
                False,
                "Espace de stockage insuffisant : "
                f"{format_bytes(required_bytes)} nécessaires, "
                f"{format_bytes(free)} disponibles.",
            )
        return True, ""
