"""Base SQLite locale : téléchargements, bibliothèque et paramètres."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Optional

from core.models import DownloadTask, LibraryItem


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS downloads (
        id TEXT PRIMARY KEY,
        url TEXT NOT NULL,
        platform TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        format_id TEXT NOT NULL DEFAULT '',
        format_label TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL DEFAULT 'video',
        ext TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'queued',
        progress REAL NOT NULL DEFAULT 0,
        downloaded_bytes INTEGER NOT NULL DEFAULT 0,
        total_bytes INTEGER NOT NULL DEFAULT 0,
        speed REAL NOT NULL DEFAULT 0,
        eta INTEGER,
        filepath TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        duration REAL,
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS library (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        download_id TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL,
        platform TEXT NOT NULL,
        filepath TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL DEFAULT 'video',
        ext TEXT NOT NULL DEFAULT '',
        size INTEGER NOT NULL DEFAULT 0,
        duration REAL,
        format_label TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_downloads_created ON downloads(created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_library_created ON library(created_at DESC)",
)


class Database:
    """Accès SQLite sérialisé par verrou (utilisable depuis plusieurs threads)."""

    def __init__(self, path: str):
        self.path = os.path.abspath(str(path))
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._closed = False
        self._conn = sqlite3.connect(
            self.path, check_same_thread=False, timeout=15.0
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            for statement in _SCHEMA:
                self._conn.execute(statement)
            self._conn.commit()

    # ------------------------------------------------------------------ utils
    def _check_open(self) -> None:
        if self._closed:
            raise sqlite3.ProgrammingError("Base de données fermée")

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                try:
                    self._conn.commit()
                finally:
                    self._conn.close()
                    self._closed = True

    # -------------------------------------------------------------- downloads
    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> DownloadTask:
        return DownloadTask(
            id=row["id"],
            url=row["url"],
            platform=row["platform"],
            title=row["title"] or "",
            format_id=row["format_id"] or "",
            format_label=row["format_label"] or "",
            kind=row["kind"] or "video",
            ext=row["ext"] or "",
            status=row["status"] or "queued",
            progress=float(row["progress"] or 0.0),
            downloaded_bytes=int(row["downloaded_bytes"] or 0),
            total_bytes=int(row["total_bytes"] or 0),
            speed=float(row["speed"] or 0.0),
            eta=int(row["eta"]) if row["eta"] is not None else None,
            filepath=row["filepath"] or "",
            error=row["error"] or "",
            duration=row["duration"],
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
        )

    def save_download(self, task: DownloadTask) -> None:
        with self._lock:
            self._check_open()
            self._conn.execute(
                """
                INSERT OR REPLACE INTO downloads (
                    id, url, platform, title, format_id, format_label, kind, ext,
                    status, progress, downloaded_bytes, total_bytes, speed, eta,
                    filepath, error, duration, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.url,
                    task.platform,
                    task.title,
                    task.format_id,
                    task.format_label,
                    task.kind,
                    task.ext,
                    task.status,
                    float(task.progress),
                    int(task.downloaded_bytes),
                    int(task.total_bytes),
                    float(task.speed),
                    int(task.eta) if task.eta is not None else None,
                    task.filepath,
                    task.error,
                    task.duration,
                    float(task.created_at),
                    float(task.updated_at),
                ),
            )
            self._conn.commit()

    def get_download(self, task_id: str) -> Optional[DownloadTask]:
        with self._lock:
            self._check_open()
            row = self._conn.execute(
                "SELECT * FROM downloads WHERE id=?", (task_id,)
            ).fetchone()
        return self._task_from_row(row) if row is not None else None

    def list_downloads(self, limit: int = 100) -> list[DownloadTask]:
        with self._lock:
            self._check_open()
            rows = self._conn.execute(
                "SELECT * FROM downloads ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._task_from_row(row) for row in rows]

    def delete_download(self, task_id: str) -> bool:
        with self._lock:
            self._check_open()
            cursor = self._conn.execute(
                "DELETE FROM downloads WHERE id=?", (task_id,)
            )
            self._conn.commit()
        return cursor.rowcount > 0

    def mark_interrupted_downloads(
        self,
        message: str = "Téléchargement interrompu. Vous pouvez réessayer.",
        now: Optional[float] = None,
    ) -> int:
        """Passe les tâches actives restantes en « interrupted » au démarrage."""
        moment = time.time() if now is None else float(now)
        with self._lock:
            self._check_open()
            cursor = self._conn.execute(
                """
                UPDATE downloads
                   SET status='interrupted', error=?, speed=0, eta=NULL,
                       updated_at=?
                 WHERE status IN ('queued', 'downloading', 'finalizing')
                """,
                (message, moment),
            )
            self._conn.commit()
        return cursor.rowcount

    # ---------------------------------------------------------------- library
    @staticmethod
    def _library_from_row(row: sqlite3.Row) -> LibraryItem:
        return LibraryItem(
            id=row["id"],
            download_id=row["download_id"] or "",
            title=row["title"] or "",
            platform=row["platform"] or "",
            filepath=row["filepath"],
            kind=row["kind"] or "video",
            ext=row["ext"] or "",
            size=int(row["size"] or 0),
            duration=row["duration"],
            format_label=row["format_label"] or "",
            created_at=float(row["created_at"]),
        )

    def save_library_item(self, item: LibraryItem) -> int:
        """Insère ou met à jour un article (clé unique : chemin du fichier)."""
        with self._lock:
            self._check_open()
            existing = self._conn.execute(
                "SELECT id FROM library WHERE filepath=?", (item.filepath,)
            ).fetchone()
            if existing is not None:
                item_id = int(existing["id"])
                self._conn.execute(
                    """
                    UPDATE library
                       SET download_id=?, title=?, platform=?, kind=?, ext=?,
                           size=?, duration=?, format_label=?, created_at=?
                     WHERE id=?
                    """,
                    (
                        item.download_id,
                        item.title,
                        item.platform,
                        item.kind,
                        item.ext,
                        int(item.size),
                        item.duration,
                        item.format_label,
                        float(item.created_at),
                        item_id,
                    ),
                )
            else:
                cursor = self._conn.execute(
                    """
                    INSERT INTO library (
                        download_id, title, platform, filepath, kind, ext, size,
                        duration, format_label, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.download_id,
                        item.title,
                        item.platform,
                        item.filepath,
                        item.kind,
                        item.ext,
                        int(item.size),
                        item.duration,
                        item.format_label,
                        float(item.created_at),
                    ),
                )
                item_id = int(cursor.lastrowid)
            self._conn.commit()
            item.id = item_id
            return item_id

    def get_library_item(self, item_id: int) -> Optional[LibraryItem]:
        with self._lock:
            self._check_open()
            row = self._conn.execute(
                "SELECT * FROM library WHERE id=?", (int(item_id),)
            ).fetchone()
        return self._library_from_row(row) if row is not None else None

    def list_library(self) -> list[LibraryItem]:
        with self._lock:
            self._check_open()
            rows = self._conn.execute(
                "SELECT * FROM library ORDER BY created_at DESC"
            ).fetchall()
        return [self._library_from_row(row) for row in rows]

    def delete_library_item(self, item_id: int) -> bool:
        with self._lock:
            self._check_open()
            cursor = self._conn.execute(
                "DELETE FROM library WHERE id=?", (int(item_id),)
            )
            self._conn.commit()
        return cursor.rowcount > 0

    def library_stats(self) -> tuple[int, int]:
        with self._lock:
            self._check_open()
            row = self._conn.execute(
                "SELECT COUNT(*) AS count, COALESCE(SUM(size), 0) AS total FROM library"
            ).fetchone()
        return int(row["count"]), int(row["total"])

    # --------------------------------------------------------------- settings
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            self._check_open()
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
        return row["value"] if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._check_open()
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, str(value)),
            )
            self._conn.commit()
