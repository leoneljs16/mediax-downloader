"""Écran d'accueil : saisie/collage d'un lien et détection de plateforme."""

from __future__ import annotations

import os

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image

from core.url_detector import detect, get_platform, supported_platforms
from core.utils import format_bytes, status_color_key, status_label, truncate
from screens.base import BaseScreen, make_scroll
from ui.components import (
    AnchorLayout,
    ClickableSurface,
    Surface,
    ghost_button,
    make_label,
    primary_button,
    style_text_field,
)

try:
    from kivymd.uix.textfield import MDTextField
except Exception:  # pragma: no cover
    MDTextField = None

ASSETS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets"
)


class HomeScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._last_url_text = ""
        self.url_field = None
        self._field_card = None
        self._error_label = None
        self._detect_label = None

    def refresh(self):
        palette = self.palette
        app = self.app
        root = BoxLayout(orientation="vertical")
        scroll, col = make_scroll(palette)

        # Marque
        brand = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(72),
            spacing=dp(10),
            padding=[0, dp(4), 0, 0],
        )
        logo_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint=(None, 1), width=dp(56)
        )
        logo_path = os.path.join(ASSETS_DIR, "images", "logo.png")
        if os.path.isfile(logo_path):
            logo = Image(
                source=logo_path,
                size_hint=(None, None),
                size=(dp(48), dp(48)),
            )
            logo_anchor.add_widget(logo)
        brand.add_widget(logo_anchor)
        brand_text = BoxLayout(
            orientation="vertical",
            size_hint=(1, 1),
            padding=[0, dp(12), 0, 0],
            spacing=0,
        )
        brand_text.add_widget(make_label("MediaX", style="hero", palette=palette))
        brand_text.add_widget(
            make_label(
                "Vidéos et audio, simplement.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        brand.add_widget(brand_text)
        col.add_widget(brand)

        # Carte de saisie du lien
        card = Surface(
            bg_key="card", palette=palette, padding=dp(16), spacing=dp(10)
        )
        self._field_card = card
        card.add_widget(
            make_label(
                "Collez un lien de vidéo ou de musique",
                style="body_bold",
                palette=palette,
            )
        )
        card.add_widget(
            make_label(
                "MediaX analyse le lien et vous propose les formats disponibles "
                "au téléchargement.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )

        field = MDTextField(
            hint_text="https://www.youtube.com/watch?v=...",
            text=self._last_url_text,
            multiline=False,
            size_hint_y=None,
            height=dp(54),
        )
        style_text_field(field, palette)
        field.bind(text=self._on_text)
        self.url_field = field
        card.add_widget(field)

        self._detect_label = make_label("", style="tiny", color_key="faint", palette=palette)
        card.add_widget(self._detect_label)

        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(46),
            spacing=dp(10),
        )
        row.add_widget(
            ghost_button(
                "Coller",
                self._paste,
                icon="content-paste",
                palette=palette,
                height=dp(46),
                size_hint_x=0.42,
            )
        )
        row.add_widget(
            primary_button(
                "Analyser",
                self._analyse,
                icon="magnify",
                palette=palette,
                height=dp(46),
                size_hint_x=0.58,
            )
        )
        card.add_widget(row)

        self._error_label = make_label("", style="tiny", color_key="error", palette=palette)
        col.add_widget(card)

        # Derniers téléchargements
        tasks = []
        try:
            tasks = app.db.list_downloads(limit=3)
        except Exception:
            tasks = []
        if tasks:
            col.add_widget(
                make_label(
                    "Derniers téléchargements",
                    style="small_bold",
                    color_key="muted",
                    palette=palette,
                )
            )
            for task in tasks:
                recent = ClickableSurface(
                    bg_key="card",
                    palette=palette,
                    padding=dp(12),
                    spacing=dp(4),
                    corner_radius=dp(14),
                )
                recent.bind(on_release=lambda *_a: self.go("downloads"))
                recent.add_widget(
                    make_label(
                        truncate(task.title, 90),
                        style="body_bold",
                        palette=palette,
                    )
                )
                meta = f"{get_platform(task.platform).name} • {status_label(task.status)}"
                if task.status == "completed" and task.total_bytes:
                    meta += f" • {format_bytes(task.total_bytes)}"
                recent.add_widget(
                    make_label(
                        meta,
                        style="small",
                        color_key=status_color_key(task.status),
                        palette=palette,
                    )
                )
                col.add_widget(recent)

        # Plateformes compatibles
        platforms_card = Surface(
            bg_key="card",
            palette=palette,
            padding=dp(14),
            spacing=dp(6),
            corner_radius=dp(16),
        )
        platforms_card.add_widget(
            make_label(
                "Plateformes compatibles",
                style="small_bold",
                color_key="muted",
                palette=palette,
            )
        )
        names = " · ".join(platform.name for platform in supported_platforms())
        platforms_card.add_widget(
            make_label(names, style="small", color_key="muted", palette=palette)
        )
        col.add_widget(platforms_card)

        # Mention légale
        legal = Surface(
            bg_key="card_alt",
            border_key="border",
            has_border=False,
            palette=palette,
            padding=dp(14),
            spacing=dp(6),
            corner_radius=dp(16),
        )
        legal.add_widget(
            make_label("Usage personnel et légal", style="body_bold", palette=palette)
        )
        legal.add_widget(
            make_label(
                "Téléchargez uniquement des contenus que vous êtes autorisé à "
                "enregistrer, pour un usage personnel. Les contenus protégés par "
                "DRM, privés ou soumis à un contrôle d'accès ne sont pas pris en "
                "charge.",
                style="small",
                color_key="muted",
                palette=palette,
            )
        )
        col.add_widget(legal)

        self._update_detection(self._last_url_text)
        root.add_widget(scroll)
        self.clear_widgets()
        self.add_widget(root)

    # ------------------------------------------------------------- détection
    def _update_detection(self, text: str):
        label = self._detect_label
        if label is None:
            return
        palette = self.palette
        if not (text or "").strip():
            label.text = "Collez un lien pour commencer."
            label.text_color = list(palette["faint"])
            return
        result = detect(text)
        if result.valid and result.platform is not None:
            label.text = f"{result.platform.name} détecté. Prêt à analyser."
            label.text_color = list(palette["primary"])
        elif result.code == "unsupported":
            label.text = "Plateforme non prise en charge."
            label.text_color = list(palette["warning"])
        else:
            label.text = "Lien invalide."
            label.text_color = list(palette["faint"])

    def _on_text(self, _field, value):
        self._last_url_text = value
        self._clear_error()
        self._update_detection(value)

    def _show_error(self, message: str):
        label = self._error_label
        card = self._field_card
        if label is None or card is None or not message:
            return
        label.text = message
        if label.parent is None:
            card.add_widget(label)

    def _clear_error(self):
        label = self._error_label
        if label is None:
            return
        label.text = ""
        if label.parent is not None:
            label.parent.remove_widget(label)

    def _paste(self, *_):
        try:
            from kivy.core.clipboard import Clipboard

            text = Clipboard.paste()
        except Exception:
            text = None
        if not text or not str(text).strip():
            self.toast("Le presse-papiers est vide ou indisponible.")
            return
        cleaned = str(text).strip()
        self._last_url_text = cleaned
        if self.url_field is not None:
            self.url_field.text = cleaned
        self._update_detection(cleaned)

    def _analyse(self, *_):
        text = self.url_field.text if self.url_field is not None else self._last_url_text
        result = detect(text)
        self._update_detection(text)
        if not result.valid or result.platform is None:
            self._show_error(result.message)
            self.toast(result.message)
            return
        self._clear_error()
        self._last_url_text = result.url
        self.go("analysis", url=result.url, platform=result.platform.key)
