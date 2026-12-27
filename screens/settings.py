"""Écran Paramètres : thème, stockage, langue, informations légales."""

from __future__ import annotations

import os

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout

from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.dialog import MDDialog

from core.utils import format_bytes
from screens.base import BaseScreen, make_scroll, screen_header
from ui.components import (
    AnchorLayout,
    ClickableSurface,
    Surface,
    ghost_button,
    make_label,
    make_switch,
)

LEGAL_TEXT = (
    "MediaX Downloader permet d'enregistrer des vidéos et audios accessibles "
    "publiquement, pour un usage personnel et dans le respect des droits "
    "d'auteur et des conditions d'utilisation des plateformes.\n\n"
    "• Aucun contournement des DRM, des contenus privés, de l'authentification "
    "ou des protections anti-robot.\n"
    "• Seuls les formats déjà muxés (image et son dans un même fichier) ou "
    "audio seul sont proposés : aucune fusion FFmpeg n'est effectuée sur "
    "l'appareil.\n"
    "• Les fichiers sont conservés sur votre appareil, dans le dossier de "
    "stockage choisi. Lors d'une lecture ou d'un partage sur Android, une copie "
    "peut être créée dans les collections multimédias du système.\n"
    "• Le moteur d'extraction est yt-dlp ; certaines plateformes ou vidéos "
    "peuvent être indisponibles."
)


class SettingsScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._dialog = None

    def refresh(self):
        palette = self.palette
        app = self.app
        root = BoxLayout(orientation="vertical")
        root.add_widget(
            screen_header(
                "Paramètres",
                subtitle="Apparence, stockage et informations",
                palette=palette,
            )
        )
        scroll, col = make_scroll(palette)

        # Apparence
        appearance = self._card(palette)
        appearance.add_widget(self._section_title("Apparence", palette))
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(44),
            spacing=dp(10),
        )
        label_anchor = AnchorLayout(anchor_x="left", anchor_y="center", size_hint_x=1)
        label_anchor.add_widget(make_label("Thème sombre", style="body_bold", palette=palette))
        row.add_widget(label_anchor)
        switch_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint=(None, 1), width=dp(62)
        )
        switch_anchor.add_widget(
            make_switch(
                active=palette.mode == "dark",
                on_change=self._on_theme_switch,
                palette=palette,
            )
        )
        row.add_widget(switch_anchor)
        appearance.add_widget(row)
        appearance.add_widget(
            make_label(
                "Activé : thème sombre (noir et bleu nuit). Désactivé : thème clair.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        col.add_widget(appearance)

        # Stockage
        storage = app.storage
        storage_card = self._card(palette)
        storage_card.add_widget(self._section_title("Stockage", palette))
        storage_card.add_widget(
            make_label("Dossier de téléchargement", style="body_bold", palette=palette)
        )
        storage_card.add_widget(
            make_label(storage.download_dir, style="small", color_key="muted", palette=palette)
        )
        try:
            count, total = app.db.library_stats()
        except Exception:
            count, total = 0, 0
        storage_card.add_widget(
            make_label(
                f"Bibliothèque : {count} média(s) • {format_bytes(total)}",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        try:
            disk_total, _disk_used, disk_free = storage.disk_stats()
        except Exception:
            disk_total, disk_free = None, None
        if disk_free is not None:
            free_text = f"Espace libre : {format_bytes(disk_free)}"
            if disk_total:
                free_text += f" sur {format_bytes(disk_total)}"
        else:
            free_text = "Espace libre : information indisponible sur cet appareil."
        storage_card.add_widget(
            make_label(free_text, style="small", color_key="muted", palette=palette)
        )
        change_btn = ghost_button(
            "Modifier le dossier",
            lambda *_a: self._open_storage_dialog(),
            icon="folder-open",
            palette=palette,
        )
        change_btn.size_hint_x = 1
        storage_card.add_widget(change_btn)
        col.add_widget(storage_card)

        # Langue
        language = self._card(palette)
        language.add_widget(self._section_title("Langue", palette))
        language.add_widget(make_label("Français", style="body_bold", palette=palette))
        language.add_widget(
            make_label(
                "L'application est proposée uniquement en français pour le moment.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        col.add_widget(language)

        # Informations
        infos = self._card(palette)
        infos.add_widget(self._section_title("Informations", palette))
        infos.add_widget(
            make_label("MediaX Downloader", style="body_bold", palette=palette)
        )
        infos.add_widget(
            make_label(
                f"Version {getattr(app, 'version', '1.0.0')} • Gratuit, sans compte, "
                "sans publicité et sans traçage.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        col.add_widget(infos)

        # Mentions légales et limites
        legal = self._card(palette, bg_key="card_alt")
        legal.add_widget(
            make_label("Mentions légales et limites", style="body_bold", palette=palette)
        )
        legal.add_widget(
            make_label(LEGAL_TEXT, style="small", color_key="muted", palette=palette)
        )
        col.add_widget(legal)

        root.add_widget(scroll)
        self.clear_widgets()
        self.add_widget(root)

    def _card(self, palette, bg_key="card"):
        return Surface(
            bg_key=bg_key, palette=palette, padding=dp(16), spacing=dp(8), corner_radius=dp(16)
        )

    def _section_title(self, text, palette):
        return make_label(text, style="small_bold", color_key="muted", palette=palette)

    def _on_theme_switch(self, _switch, value):
        app = self.app
        if app is None:
            return
        mode = "dark" if value else "light"
        if app.palette.mode != mode:
            app.set_theme(mode)

    def _open_storage_dialog(self):
        palette = self.palette
        storage = self.app.storage
        try:
            locations = storage.available_locations()
        except Exception:
            locations = []
        content = MDBoxLayout(
            orientation="vertical",
            spacing=dp(8),
            adaptive_height=True,
            padding=[dp(4), dp(8), dp(4), 0],
        )
        content.add_widget(
            make_label("Choisir un dossier de stockage", style="subheading", palette=palette)
        )
        content.add_widget(
            make_label(
                "Les nouveaux téléchargements seront enregistrés dans le dossier choisi.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        dialog = MDDialog(type="custom", content_cls=content, auto_dismiss=True)
        try:
            dialog.md_bg_color = list(palette["surface"])
        except Exception:
            pass
        current_real = os.path.realpath(storage.download_dir)
        for location in locations:
            is_current = os.path.realpath(location.path) == current_real
            item = ClickableSurface(
                palette=palette,
                bg_key="card_alt",
                has_border=False,
                corner_radius=dp(12),
                padding=dp(10),
                spacing=dp(2),
                size_hint_x=1,
            )
            item.add_widget(
                make_label(location.label, style="small_bold", palette=palette)
            )
            item.add_widget(
                make_label(location.path, style="tiny", color_key="muted", palette=palette)
            )
            if is_current:
                status_text = "Dossier actuel"
                color_key = "success"
            elif location.writable:
                status_text = "Disponible"
                color_key = "primary"
            else:
                status_text = "Non accessible en écriture"
                color_key = "warning"
            item.add_widget(
                make_label(status_text, style="tiny", color_key=color_key, palette=palette)
            )
            if not is_current and location.writable:
                item.bind(
                    on_release=lambda *_a, p=location.path: self._choose_dir(p, dialog)
                )
            elif not location.writable:
                item.opacity = 0.55
            content.add_widget(item)
        from kivymd.uix.button import MDFlatButton

        close_button = MDFlatButton(text="Fermer", font_size=sp(13))
        close_button.theme_text_color = "Custom"
        close_button.text_color = list(palette["muted"])
        close_button.bind(on_release=lambda *_a: dialog.dismiss())
        dialog.buttons = [close_button]
        self._dialog = dialog
        dialog.open()

    def _choose_dir(self, path, dialog):
        ok, message = self.app.change_storage_dir(path)
        if ok:
            try:
                dialog.dismiss()
            except Exception:
                pass
        self.toast(message)
        if ok:
            self.refresh()
