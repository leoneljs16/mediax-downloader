"""Bibliothèque des médias téléchargés, groupés par date."""

from __future__ import annotations

import os

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout

from core.url_detector import get_platform
from core.utils import (
    date_bucket,
    format_bytes,
    format_date,
    format_duration,
    truncate,
)
from screens.base import BaseScreen, empty_state, make_scroll, screen_header
from ui.components import (
    AnchorLayout,
    ClickableSurface,
    Surface,
    confirm_dialog,
    ghost_button,
    make_label,
)

FILTERS = (("all", "Tous"), ("video", "Vidéos"), ("audio", "Audio"))


class LibraryScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.kind_filter = "all"

    def refresh(self):
        palette = self.palette
        app = self.app
        root = BoxLayout(orientation="vertical")
        root.add_widget(
            screen_header(
                "Bibliothèque",
                subtitle="Vos médias enregistrés sur l'appareil",
                palette=palette,
            )
        )
        root.add_widget(self._build_filters(palette))

        try:
            items = app.db.list_library()
        except Exception:
            items = []
        if self.kind_filter in ("video", "audio"):
            items = [item for item in items if item.kind == self.kind_filter]
        total_size = sum(int(item.size or 0) for item in items)

        scroll, col = make_scroll(
            palette, padding=[dp(16), dp(4), dp(16), dp(28)]
        )
        if items:
            col.add_widget(
                make_label(
                    f"{len(items)} média(s) • {format_bytes(total_size)}",
                    style="small",
                    color_key="muted",
                    palette=palette,
                )
            )
            current_bucket = None
            for item in items:
                bucket = date_bucket(item.created_at)
                if bucket != current_bucket:
                    current_bucket = bucket
                    col.add_widget(
                        make_label(
                            bucket,
                            style="small_bold",
                            color_key="muted",
                            palette=palette,
                        )
                    )
                col.add_widget(self._build_item_card(item, palette))
        else:
            if self.kind_filter == "all":
                message = (
                    "Les vidéos et audios téléchargés apparaîtront ici, prêts à "
                    "être lus ou partagés."
                )
            elif self.kind_filter == "video":
                message = "Aucune vidéo téléchargée pour le moment."
            else:
                message = "Aucun fichier audio téléchargé pour le moment."
            col.add_widget(
                empty_state(
                    palette,
                    "folder",
                    "Bibliothèque vide",
                    message,
                    action_text="Aller à l'accueil",
                    action=lambda: self.go("home"),
                )
            )
        root.add_widget(scroll)
        self.clear_widgets()
        self.add_widget(root)

    def _build_filters(self, palette):
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(46),
            spacing=dp(8),
            padding=[dp(16), 0, dp(16), dp(8)],
        )
        for key, label in FILTERS:
            active = key == self.kind_filter
            segment = ClickableSurface(
                palette=palette,
                adaptive_height=False,
                bg_key="primary" if active else "card_alt",
                has_border=False,
                corner_radius=dp(12),
                padding=[dp(4), 0, dp(4), 0],
                size_hint_x=1,
            )
            inner = AnchorLayout(anchor_x="center", anchor_y="center")
            inner.add_widget(
                make_label(
                    label,
                    style="small_bold" if active else "small",
                    color_key="button_text" if active else "muted",
                    palette=palette,
                    halign="center",
                )
            )
            segment.add_widget(inner)
            segment.bind(on_release=lambda *_a, k=key: self._set_filter(k))
            row.add_widget(segment)
        return row

    def _set_filter(self, key: str):
        if key == self.kind_filter:
            return
        self.kind_filter = key
        self.refresh()

    def _build_item_card(self, item, palette):
        exists = os.path.isfile(item.filepath)
        platform = get_platform(item.platform)
        card = Surface(
            bg_key="card", palette=palette, padding=dp(12), spacing=dp(5), corner_radius=dp(16)
        )
        card.add_widget(
            make_label(platform.name, style="tiny", color_key="primary", palette=palette, bold=True)
        )
        card.add_widget(
            make_label(truncate(item.title, 130), style="body_bold", palette=palette)
        )
        meta_parts = []
        kind_label = "Vidéo" if item.kind == "video" else "Audio"
        if item.format_label:
            meta_parts.append(item.format_label)
        else:
            meta_parts.append(kind_label)
        if item.size:
            meta_parts.append(format_bytes(item.size))
        if item.duration:
            meta_parts.append(format_duration(item.duration))
        date_text = format_date(item.created_at)
        if date_text:
            meta_parts.append(date_text)
        card.add_widget(
            make_label(
                " • ".join(meta_parts),
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        if not exists:
            card.add_widget(
                make_label(
                    "Fichier introuvable sur l'appareil",
                    style="tiny",
                    color_key="error",
                    palette=palette,
                )
            )
        actions = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(8)
        )

        def add_button(text, callback, icon, color_key, enabled=True):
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
            if not enabled:
                button.disabled = True
                button.opacity = 0.45
            actions.add_widget(button)

        add_button(
            "Lire",
            lambda *_a: self._open(item),
            "play",
            "primary",
            enabled=exists,
        )
        add_button(
            "Partager",
            lambda *_a: self._share(item),
            "share-variant",
            "primary",
            enabled=exists,
        )
        add_button(
            "Supprimer",
            lambda *_a: self._confirm_delete(item),
            "delete",
            "error",
        )
        card.add_widget(actions)
        return card

    # ------------------------------------------------------------- actions
    def _open(self, item):
        ok, message = self.app.open_path(item.filepath)
        if not ok and message:
            self.toast(message)

    def _share(self, item):
        ok, message = self.app.share_path(item.filepath, item.title)
        if message:
            self.toast(message)

    def _confirm_delete(self, item):
        palette = self.palette
        confirm_dialog(
            "Supprimer ce média ?",
            f"« {truncate(item.title, 70)} » sera supprimé de l'appareil et retiré "
            "de la bibliothèque. Cette action est définitive.",
            lambda: self._delete(item),
            confirm_text="Supprimer",
            cancel_text="Annuler",
            danger=True,
            palette=palette,
        )

    def _delete(self, item):
        ok, message = self.app.delete_library_item(item)
        if message:
            self.toast(message)

    def on_download_event(self, event: str, payload):
        if event in ("library_changed", "removed"):
            self.refresh()
