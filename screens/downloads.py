"""Écran des téléchargements : file d'attente, progression, actions."""

from __future__ import annotations

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout

from core.utils import (
    clamp,
    format_bytes,
    format_eta,
    format_percent,
    format_speed,
    status_color_key,
    status_label,
    truncate,
)
from screens.base import BaseScreen, empty_state, make_scroll, screen_header
from ui.components import (
    MXProgressBar,
    Surface,
    ghost_button,
    make_label,
)

FILL_BY_STATUS = {
    "queued": "muted",
    "downloading": "accent",
    "finalizing": "accent",
    "completed": "success",
    "error": "error",
    "canceled": "faint",
    "interrupted": "warning",
}


class DownloadsScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cards = {}
        self._built = False

    def refresh(self):
        palette = self.palette
        app = self.app
        root = BoxLayout(orientation="vertical")
        root.add_widget(screen_header("Téléchargements", palette=palette))
        scroll, col = make_scroll(palette)
        self._cards = {}
        try:
            tasks = app.db.list_downloads(limit=100)
        except Exception:
            tasks = []
        if not tasks:
            col.add_widget(
                empty_state(
                    palette,
                    "download",
                    "Aucun téléchargement",
                    "Collez un lien depuis l'accueil pour lancer votre premier "
                    "téléchargement.",
                    action_text="Aller à l'accueil",
                    action=lambda: self.go("home"),
                )
            )
        else:
            active_count = sum(1 for task in tasks if task.is_active)
            if active_count:
                col.add_widget(
                    make_label(
                        f"{active_count} téléchargement(s) en cours",
                        style="small",
                        color_key="muted",
                        palette=palette,
                    )
                )
            for task in tasks:
                refs = self._build_card(task, palette)
                self._cards[task.id] = refs
                col.add_widget(refs["card"])
        root.add_widget(scroll)
        self.clear_widgets()
        self.add_widget(root)
        self._built = True

    # -------------------------------------------------------------- carte
    def _build_card(self, task, palette):
        card = Surface(
            bg_key="card", palette=palette, padding=dp(14), spacing=dp(6), corner_radius=dp(16)
        )
        title = make_label(
            truncate(task.title, 140), style="body_bold", palette=palette
        )
        card.add_widget(title)

        status_row = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(22), spacing=dp(6)
        )
        status = make_label(
            status_label(task.status),
            style="tiny",
            color_key=status_color_key(task.status),
            palette=palette,
            size_hint_x=0.78,
        )
        percent = make_label(
            format_percent(task.progress),
            style="tiny",
            color_key="muted",
            palette=palette,
            halign="right",
            size_hint_x=0.22,
        )
        status_row.add_widget(status)
        status_row.add_widget(percent)
        card.add_widget(status_row)

        progress = MXProgressBar(
            ratio=clamp(task.progress / 100.0, 0.0, 1.0), palette=palette
        )
        progress.fill_color = list(
            palette[FILL_BY_STATUS.get(task.status, "primary")]
        )
        card.add_widget(progress)

        meta = make_label("", style="small", color_key="muted", palette=palette)
        card.add_widget(meta)
        error = None
        if task.error:
            error = make_label(
                task.error, style="small", color_key="error", palette=palette
            )
            card.add_widget(error)
        actions = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(8)
        )
        card.add_widget(actions)
        refs = {
            "card": card,
            "title": title,
            "status": status,
            "percent": percent,
            "progress": progress,
            "meta": meta,
            "error": error,
            "actions": actions,
            "status_value": None,
        }
        self._apply_card(refs, task, palette)
        return refs

    def _meta_text(self, task) -> str:
        parts = [task.format_label] if task.format_label else []
        if task.status in ("downloading", "finalizing"):
            if task.total_bytes > 0:
                parts.append(f"{format_bytes(task.downloaded_bytes)} / {format_bytes(task.total_bytes)}")
            elif task.downloaded_bytes > 0:
                parts.append(format_bytes(task.downloaded_bytes))
            speed = format_speed(task.speed)
            if speed:
                parts.append(speed)
            eta = format_eta(task.eta)
            if eta:
                parts.append(eta)
        elif task.status == "queued":
            if task.total_bytes > 0:
                parts.append(f"Taille estimée : {format_bytes(task.total_bytes)}")
        else:
            size = task.total_bytes or task.downloaded_bytes
            if size:
                parts.append(format_bytes(size))
        return " • ".join(parts)

    def _apply_card(self, refs, task, palette):
        refs["title"].text = truncate(task.title, 140)
        refs["status"].text = status_label(task.status)
        refs["status"].text_color = list(palette[status_color_key(task.status)])
        refs["percent"].text = format_percent(task.progress)
        refs["progress"].ratio = clamp(task.progress / 100.0, 0.0, 1.0)
        refs["progress"].fill_color = list(
            palette[FILL_BY_STATUS.get(task.status, "primary")]
        )
        refs["meta"].text = self._meta_text(task)
        message = task.error or ""
        error = refs["error"]
        if message:
            if error is None:
                error = make_label(
                    message, style="small", color_key="error", palette=palette
                )
                refs["error"] = error
                refs["card"].add_widget(error, index=1)
            else:
                error.text = message
        elif error is not None:
            refs["card"].remove_widget(error)
            refs["error"] = None
        if refs["status_value"] != task.status:
            refs["status_value"] = task.status
            self._fill_actions(refs, task, palette)

    def _fill_actions(self, refs, task, palette):
        row = refs["actions"]
        row.clear_widgets()
        task_id = task.id

        def add_button(text, callback, icon, color_key):
            button = ghost_button(
                text,
                callback,
                icon=icon,
                palette=palette,
                color_key=color_key,
                height=dp(38),
                font_size=sp(12),
            )
            button.size_hint_x = 1
            row.add_widget(button)

        if task.is_active:
            add_button(
                "Annuler",
                lambda *_a: self._cancel(task_id),
                "close",
                "error",
            )
        elif task.status == "completed":
            filepath = task.filepath
            add_button(
                "Lire",
                lambda *_a: self._open(filepath),
                "play",
                "primary",
            )
            add_button(
                "Partager",
                lambda *_a: self._share(filepath, task.title),
                "share-variant",
                "primary",
            )
            add_button(
                "Retirer",
                lambda *_a: self._remove(task_id),
                "delete",
                "muted",
            )
        else:
            add_button(
                "Réessayer",
                lambda *_a: self._retry(task_id),
                "refresh",
                "primary",
            )
            add_button(
                "Retirer",
                lambda *_a: self._remove(task_id),
                "delete",
                "muted",
            )

    # ----------------------------------------------------------- actions
    def _cancel(self, task_id: str):
        if not self.app.dm.cancel(task_id):
            self.toast("Ce téléchargement n'est plus actif.")

    def _retry(self, task_id: str):
        if self.app.dm.retry(task_id):
            self.toast("Téléchargement relancé.")
        else:
            self.toast("Impossible de relancer ce téléchargement.")

    def _remove(self, task_id: str):
        ok, message = self.app.dm.remove_task(task_id)
        self.toast(message)

    def _open(self, filepath: str):
        ok, message = self.app.open_path(filepath)
        if not ok and message:
            self.toast(message)

    def _share(self, filepath: str, title: str):
        ok, message = self.app.share_path(filepath, title)
        if message:
            self.toast(message)

    # ------------------------------------------------------------ events
    def on_download_event(self, event: str, payload):
        if not self._built:
            return
        if event == "update" and payload is not None:
            refs = self._cards.get(payload.id)
            if refs is None:
                self.refresh()
                return
            self._apply_card(refs, payload, self.palette)
        elif event == "removed":
            self.refresh()
