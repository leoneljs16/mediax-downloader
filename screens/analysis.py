"""Écran d'analyse d'un lien : chargement, erreurs, choix du format."""

from __future__ import annotations

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from kivymd.uix.spinner import MDSpinner

from core.errors import AnalysisError, classify_exception
from core.models import MediaInfo
from core.url_detector import detect_platform, get_platform, platform_by_key
from core.utils import format_duration
from screens.base import BaseScreen, make_scroll, screen_header
from ui.components import (
    AnchorLayout,
    ClickableSurface,
    IconBadge,
    Surface,
    ghost_button,
    make_label,
    primary_button,
)

ERROR_HINTS = {
    "drm": "MediaX ne contourne pas les protections DRM.",
    "bot": "La plateforme demande une vérification anti-robot : ouvrez le lien dans votre navigateur.",
    "restricted": "Ce contenu est privé ou restreint : il n'est pas accessible sans autorisation.",
    "age": "Ce contenu est soumis à une vérification d'âge et ne peut pas être analysé ici.",
    "region": "Ce contenu n'est pas disponible depuis votre région.",
    "unsupported": "Ce type de contenu n'est pas pris en charge par l'analyseur.",
    "no_formats": "Les formats séparés (vidéo seule et audio seul) nécessitent une fusion non disponible dans cette version.",
    "live": "Les diffusions en direct ne peuvent pas être téléchargées.",
    "unavailable": "Le contenu est indisponible ou a été retiré.",
    "blocked": "La plateforme bloque les requêtes automatisées pour ce contenu.",
    "network": "Vérifiez votre connexion Internet puis réessayez.",
    "dependency": "Le moteur d'analyse (yt-dlp) est introuvable sur cet appareil.",
}


class AnalysisScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.url = ""
        self.platform_key = ""
        self.info = None
        self.error_code = ""
        self.error_message = ""
        self.loading = False
        self.selected_kind = "video"
        self.selected_format_id = ""
        self._format_cards = []
        self._token = 0

    # ------------------------------------------------------------ chargement
    def load(self, url: str, platform_key: str = ""):
        self._token += 1
        token = self._token
        self.url = url or ""
        self.platform_key = platform_key or ""
        self.info = None
        self.error_code = ""
        self.error_message = ""
        self.selected_kind = "video"
        self.selected_format_id = ""
        self._format_cards = []
        self.loading = True
        self.refresh()
        analyze = self.app.analyze_url if self.app is not None else None
        target_url = self.url
        target_platform = self.platform_key
        worker = threading.Thread(
            target=self._worker,
            args=(token, analyze, target_url, target_platform),
            name="mediax-analyze",
            daemon=True,
        )
        worker.start()

    def _worker(self, token, analyze, url, platform_key):
        info = None
        error = None
        try:
            if analyze is None:
                raise AnalysisError("dependency", "Le moteur d'analyse est indisponible.")
            info = analyze(url, platform_key)
            if not isinstance(info, MediaInfo):
                raise AnalysisError("unknown", "Réponse d'analyse inattendue.")
        except AnalysisError as exc:
            error = (exc.code, exc.message)
        except Exception as exc:
            code, message = classify_exception(exc)
            error = (code, message)
        Clock.schedule_once(lambda dt: self._deliver(token, info, error), 0)

    def _deliver(self, token, info, error):
        if token != self._token:
            return
        self.loading = False
        if error is not None:
            self.error_code, self.error_message = error
            self.info = None
        else:
            self.info = info
            if info.formats_video:
                self.selected_kind = "video"
            elif info.formats_audio:
                self.selected_kind = "audio"
            formats = info.formats_for(self.selected_kind)
            if formats:
                self.selected_format_id = formats[0].format_id
        self.refresh()

    # -------------------------------------------------------------- rendu
    def refresh(self):
        palette = self.palette
        root = BoxLayout(orientation="vertical")
        if self.loading:
            root.add_widget(
                screen_header("Analyse du lien", back=lambda: self.go("home"), palette=palette)
            )
            root.add_widget(self._build_loading(palette))
        elif self.error_code:
            root.add_widget(
                screen_header("Analyse impossible", back=lambda: self.go("home"), palette=palette)
            )
            scroll, col = make_scroll(palette)
            col.add_widget(self._build_error(palette))
            root.add_widget(scroll)
        elif self.info is not None:
            root.add_widget(
                screen_header("Choisir un format", back=lambda: self.go("home"), palette=palette)
            )
            scroll, col = make_scroll(palette)
            self._build_success(col, palette)
            root.add_widget(scroll)
            footer = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(72),
                padding=[dp(16), dp(8), dp(16), dp(10)],
            )
            button = primary_button(
                "Télécharger",
                self._download,
                icon="download",
                palette=palette,
                height=dp(48),
            )
            button.size_hint_x = 1
            footer.add_widget(button)
            root.add_widget(footer)
        else:
            root.add_widget(
                screen_header("Analyse du lien", back=lambda: self.go("home"), palette=palette)
            )
            self.loading = True
            root.add_widget(self._build_loading(palette))
        self.clear_widgets()
        self.add_widget(root)

    def _build_loading(self, palette):
        box = BoxLayout(
            orientation="vertical",
            padding=[dp(24), dp(52), dp(24), dp(24)],
            spacing=dp(14),
        )
        spinner_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint_y=None, height=dp(64)
        )
        spinner = MDSpinner(
            size_hint=(None, None),
            size=(dp(48), dp(48)),
            color=list(palette["primary"]),
            active=True,
        )
        spinner_anchor.add_widget(spinner)
        box.add_widget(spinner_anchor)
        box.add_widget(
            make_label(
                "Analyse en cours",
                style="heading",
                palette=palette,
                halign="center",
            )
        )
        box.add_widget(
            make_label(
                "Récupération des informations et des formats disponibles…",
                style="small",
                color_key="muted",
                palette=palette,
                halign="center",
            )
        )
        box.add_widget(
            make_label(
                self.url,
                style="tiny",
                color_key="faint",
                palette=palette,
                halign="center",
                shorten=True,
                max_lines=2,
            )
        )
        return box

    def _build_error(self, palette):
        card = Surface(
            bg_key="card", palette=palette, padding=dp(18), spacing=dp(12), corner_radius=dp(18)
        )
        badge_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint_y=None, height=dp(62)
        )
        badge_anchor.add_widget(
            IconBadge(
                icon="alert-circle",
                color_key="error",
                palette=palette,
                badge_size=dp(52),
            )
        )
        card.add_widget(badge_anchor)
        card.add_widget(
            make_label(
                "Impossible d'analyser ce lien",
                style="heading",
                palette=palette,
                halign="center",
            )
        )
        card.add_widget(
            make_label(
                self.error_message or "Une erreur est survenue pendant l'analyse.",
                style="body",
                color_key="muted",
                palette=palette,
                halign="center",
            )
        )
        hint = ERROR_HINTS.get(self.error_code, "")
        if hint:
            card.add_widget(
                make_label(
                    hint,
                    style="small",
                    color_key="faint",
                    palette=palette,
                    halign="center",
                )
            )
        platform = platform_by_key(self.platform_key) or detect_platform(self.url)
        if platform is not None:
            official = primary_button(
                f"Ouvrir sur {platform.name}",
                lambda *_: self.app.open_external_url(self.url),
                icon="open-in-new",
                palette=palette,
            )
            official.size_hint_x = 1
            card.add_widget(official)
        retry = ghost_button(
            "Réessayer",
            lambda *_: self.load(self.url, self.platform_key),
            icon="refresh",
            palette=palette,
        )
        retry.size_hint_x = 1
        card.add_widget(retry)
        back = ghost_button(
            "Retour à l'accueil",
            lambda *_: self.go("home"),
            icon="arrow-left",
            palette=palette,
            color_key="muted",
        )
        back.size_hint_x = 1
        card.add_widget(back)
        return card

    def _build_success(self, col, palette):
        info = self.info
        platform = get_platform(info.platform_key)
        card = Surface(
            bg_key="card", palette=palette, padding=dp(16), spacing=dp(6), corner_radius=dp(18)
        )
        card.add_widget(
            make_label(platform.name, style="small_bold", color_key="primary", palette=palette)
        )
        card.add_widget(
            make_label(info.title, style="subheading", palette=palette)
        )
        meta_parts = []
        if info.uploader:
            meta_parts.append(info.uploader)
        if info.duration:
            meta_parts.append(format_duration(info.duration))
        if meta_parts:
            card.add_widget(
                make_label(
                    " • ".join(meta_parts),
                    style="small",
                    color_key="muted",
                    palette=palette,
                )
            )
        if info.playlist_item:
            card.add_widget(
                make_label(
                    "Playlist détectée : seul le premier élément est analysé.",
                    style="tiny",
                    color_key="faint",
                    palette=palette,
                )
            )
        col.add_widget(card)

        kinds = []
        if info.formats_video:
            kinds.append(("video", "Vidéo"))
        if info.formats_audio:
            kinds.append(("audio", "Audio"))
        if not kinds:
            return
        if self.selected_kind not in [k for k, _ in kinds]:
            self.selected_kind = kinds[0][0]
        formats = info.formats_for(self.selected_kind)
        if formats and info.find_format(self.selected_kind, self.selected_format_id) is None:
            self.selected_format_id = formats[0].format_id

        tabs = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(42),
            spacing=dp(8),
        )
        for kind, label_text in kinds:
            active = kind == self.selected_kind
            tab = ClickableSurface(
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
                    label_text,
                    style="body_bold" if active else "body",
                    color_key="button_text" if active else "muted",
                    palette=palette,
                    halign="center",
                )
            )
            tab.add_widget(inner)
            tab.bind(on_release=lambda *_a, k=kind: self._select_kind(k))
            tabs.add_widget(tab)
        col.add_widget(tabs)

        recom = formats[0] if formats else None
        self._format_cards = []
        for fmt in formats:
            selected = fmt.format_id == self.selected_format_id
            option = ClickableSurface(
                palette=palette,
                bg_key="card_alt" if selected else "card",
                border_key="primary" if selected else "border",
                border_width=dp(1.5) if selected else dp(1),
                corner_radius=dp(14),
                padding=dp(12),
                spacing=dp(4),
            )
            option.add_widget(
                make_label(fmt.label, style="body_bold", palette=palette)
            )
            option.add_widget(
                make_label(fmt.detail, style="small", color_key="muted", palette=palette)
            )
            parts = []
            if recom is not None and fmt.format_id == recom.format_id:
                parts.append("Recommandé")
            if selected:
                parts.append("Sélectionné")
            marker = make_label(
                " • ".join(parts) if parts else " ",
                style="tiny",
                color_key="primary" if selected else "accent",
                palette=palette,
                bold=bool(parts),
            )
            option.add_widget(marker)
            option.bind(
                on_release=lambda *_a, k=self.selected_kind, fid=fmt.format_id: self._select_format(k, fid)
            )
            self._format_cards.append(
                {
                    "id": fmt.format_id,
                    "card": option,
                    "marker": marker,
                    "recommended": recom is not None and fmt.format_id == recom.format_id,
                }
            )
            col.add_widget(option)

        col.add_widget(
            make_label(
                "Téléchargement réservé à un usage personnel. Respectez les droits "
                "d'auteur et les conditions d'utilisation des plateformes.",
                style="tiny",
                color_key="faint",
                palette=palette,
            )
        )

    # ------------------------------------------------------------- sélection
    def _select_kind(self, kind: str):
        if kind == self.selected_kind or self.info is None:
            return
        formats = self.info.formats_for(kind)
        if not formats:
            return
        self.selected_kind = kind
        self.selected_format_id = formats[0].format_id
        self.refresh()

    def _select_format(self, kind: str, format_id: str):
        if self.info is None:
            return
        fmt = self.info.find_format(kind, format_id)
        if fmt is None:
            return
        self.selected_format_id = format_id
        palette = self.palette
        for entry in self._format_cards:
            selected = entry["id"] == format_id
            card = entry["card"]
            card.bg_key = "card_alt" if selected else "card"
            card.border_key = "primary" if selected else "border"
            card.border_width = dp(1.5) if selected else dp(1)
            parts = []
            if entry["recommended"]:
                parts.append("Recommandé")
            if selected:
                parts.append("Sélectionné")
            marker = entry["marker"]
            marker.text = " • ".join(parts) if parts else " "
            marker.text_color = list(
                palette["primary"] if selected else palette["accent"]
            )

    def _download(self, *_):
        if self.info is None:
            return
        fmt = self.info.find_format(self.selected_kind, self.selected_format_id)
        if fmt is None:
            self.toast("Sélectionnez d'abord un format.")
            return
        app = self.app
        target_url = self.info.webpage_url or self.url
        platform_key = self.info.platform_key or self.platform_key
        started = app.start_download(target_url, platform_key, self.info, fmt)
        if started is None:
            self.toast("Impossible de démarrer le téléchargement.")
            return
        self.go("downloads")
