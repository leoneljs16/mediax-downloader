"""Conteneur racine : gestion des écrans et barre de navigation."""

from __future__ import annotations

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, Line
from kivy.metrics import dp, sp
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import FadeTransition, ScreenManager

from ui.components import ClickableSurface, make_icon, make_label, watch_palette

NAV_ITEMS = (
    ("home", "home", "Accueil"),
    ("downloads", "download", "Téléchargements"),
    ("library", "folder", "Bibliothèque"),
    ("settings", "cog", "Paramètres"),
)


class NavItem(ClickableSurface):
    active = ObjectProperty(False, allownone=True)
    key = StringProperty("")
    icon_name = StringProperty("home")
    label_text = StringProperty("Accueil")

    def __init__(self, palette=None, **kwargs):
        kwargs.update(
            orientation="vertical",
            adaptive_height=False,
            bg_key=None,
            border_key=None,
            has_border=False,
            corner_radius=dp(14),
            padding=[dp(1), dp(8), dp(1), dp(4)],
            spacing=dp(2),
            size_hint_y=1,
            size_hint_x=1,
        )
        super().__init__(**kwargs)
        self.palette = palette
        self._icon = make_icon(self.icon_name, "muted", palette=palette, size=sp(21))
        self._icon.size_hint = (1, None)
        self._icon.height = dp(25)
        self._icon.halign = "center"
        self._icon.valign = "middle"
        self._label = make_label(
            self.label_text,
            style="tiny",
            color_key="muted",
            palette=palette,
            halign="center",
            font_size=sp(9),
            bold=False,
        )
        self.add_widget(self._icon)
        self.add_widget(self._label)
        self.set_active(bool(self.active))

    def set_active(self, active: bool) -> None:
        self.active = active
        palette = self.palette
        if palette is None:
            return
        if active:
            self.bg_color = [palette["primary"][0], palette["primary"][1], palette["primary"][2], 0.16]
            icon_color = palette["primary"]
            label_color = palette["text"]
            self._label.bold = True
        else:
            self.bg_color = [0, 0, 0, 0]
            icon_color = palette["muted"]
            label_color = palette["muted"]
            self._label.bold = False
        self._icon.text_color = list(icon_color)
        self._label.text_color = list(label_color)


class RootWidget(BoxLayout):
    palette = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        palette = kwargs.pop("palette", None) or App.get_running_app().palette
        kwargs.update(orientation="vertical")
        super().__init__(**kwargs)
        self.palette = palette
        self._nav_items = {}
        self._build_background()
        self.sm = ScreenManager(transition=FadeTransition(duration=0.12))
        self.sm.size_hint_y = 1
        self.add_widget(self.sm)
        self._build_screens()
        self._build_nav()
        self._update_nav()
        self._watch_palette()

    def _build_background(self):
        with self.canvas.before:
            self._bg_color = Color(*self.palette["bg"])
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

    def _update_bg(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def _watch_palette(self):
        palette = self.palette

        def _apply(obj, palette_obj):
            obj._bg_color.rgba = palette_obj["bg"]
            obj._nav_color.rgba = palette_obj["nav_bg"]
            obj._nav_line_color.rgba = palette_obj["border"]
            obj._update_bg()
            obj._update_nav_bg()

        watch_palette(self, _apply, palette, keys=["bg", "nav_bg", "border"])

    def _build_screens(self):
        from screens.analysis import AnalysisScreen
        from screens.downloads import DownloadsScreen
        from screens.home import HomeScreen
        from screens.library import LibraryScreen
        from screens.settings import SettingsScreen

        for cls, name in (
            (HomeScreen, "home"),
            (AnalysisScreen, "analysis"),
            (DownloadsScreen, "downloads"),
            (LibraryScreen, "library"),
            (SettingsScreen, "settings"),
        ):
            screen = cls(name=name, root_widget=self)
            self.sm.add_widget(screen)

    def _build_nav(self):
        palette = self.palette
        self.nav = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(62),
            spacing=dp(2),
            padding=[dp(4), dp(2), dp(4), dp(4)],
        )
        with self.nav.canvas.before:
            self._nav_color = Color(*palette["nav_bg"])
            self._nav_rect = Rectangle(pos=self.nav.pos, size=self.nav.size)
            self._nav_line_color = Color(*palette["border"])
            self._nav_line = Line(width=dp(1))
        self.nav.bind(pos=self._update_nav_bg, size=self._update_nav_bg)
        for key, icon, label in NAV_ITEMS:
            item = NavItem(key=key, icon_name=icon, label_text=label, palette=palette)
            item.bind(on_release=lambda *_w, k=key: self.go(k))
            self._nav_items[key] = item
            self.nav.add_widget(item)
        self.add_widget(self.nav)
        self._update_nav_bg()

    def _update_nav_bg(self, *_):
        if not hasattr(self, "_nav_rect"):
            return
        self._nav_rect.pos = self.nav.pos
        self._nav_rect.size = self.nav.size
        self._nav_line.points = [
            self.nav.x,
            self.nav.top,
            self.nav.right,
            self.nav.top,
        ]

    def go(self, name: str, **kwargs) -> None:
        if name == "analysis":
            screen = self.sm.get_screen("analysis")
            screen.load(kwargs.get("url", ""), kwargs.get("platform", ""))
        changed = self.sm.current != name
        if changed:
            self.sm.current = name
        else:
            if name == "analysis":
                self.sm.get_screen("analysis").refresh()
            else:
                current = self.sm.current_screen
                if hasattr(current, "refresh"):
                    current.refresh()
        self._update_nav()

    def _update_nav(self):
        current = self.sm.current
        visible = current != "analysis"
        self.nav.height = dp(62) if visible else 0
        self.nav.opacity = 1.0 if visible else 0.0
        for key, item in self._nav_items.items():
            item.set_active(key == current)

    def on_theme_changed(self):
        for item in self._nav_items.values():
            item.palette = self.palette
            item.set_active(item.key == self.sm.current)
        for screen in list(self.sm.screens):
            try:
                screen.refresh()
            except Exception:
                pass
        self._update_nav()

    def handle_download_event(self, event, payload):
        current = self.sm.current_screen
        if current is not None and hasattr(current, "on_download_event"):
            try:
                current.on_download_event(event, payload)
            except Exception:
                pass
        elif event == "library_changed":
            screen = self.sm.get_screen("library")
            if hasattr(screen, "on_download_event"):
                screen.on_download_event(event, payload)
