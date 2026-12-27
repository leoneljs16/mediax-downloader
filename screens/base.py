"""Écran de base et utilitaires de mise en page."""

from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp, sp
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from ui.components import (
    AnchorLayout,
    IconBadge,
    icon_button,
    make_label,
    primary_button,
    show_snackbar,
)


class BaseScreen(Screen):
    root_widget = ObjectProperty(None, allownone=True)

    @property
    def app(self):
        return App.get_running_app()

    @property
    def palette(self):
        return self.app.palette

    def refresh(self) -> None:
        """Reconstruit le contenu de l'écran avec les données actuelles."""

    def on_pre_enter(self, *args) -> None:
        self.refresh()

    def on_download_event(self, event: str, payload) -> None:
        pass

    def toast(self, text: str, duration: float = 2.8) -> None:
        show_snackbar(text, duration=duration, palette=self.palette)

    def go(self, name: str, **kwargs) -> None:
        root = self.root_widget
        if root is not None:
            root.go(name, **kwargs)


def make_scroll(palette, padding=None):
    scroll = ScrollView(
        do_scroll_x=False,
        bar_width=dp(3),
        bar_color=list(palette["primary"]),
        bar_inactive_color=list(palette["border"]),
        effect_cls="ScrollEffect",
    )
    content = BoxLayout(
        orientation="vertical",
        size_hint=(1, None),
        spacing=dp(12),
        padding=padding or [dp(16), dp(8), dp(16), dp(28)],
    )
    content.bind(minimum_height=content.setter("height"))
    scroll.add_widget(content)
    return scroll, content


def screen_header(title: str, subtitle: str = "", back=None, palette=None, right=None):
    palette = palette or App.get_running_app().palette
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(66),
        padding=[dp(8), 0, dp(8), 0],
        spacing=dp(4),
    )
    if back is not None:
        anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint=(None, 1), width=dp(46)
        )
        anchor.add_widget(
            icon_button(
                "arrow-left",
                on_release=lambda *_: back(),
                palette=palette,
                color_key="text",
            )
        )
        row.add_widget(anchor)
    text_col = BoxLayout(
        orientation="vertical",
        size_hint=(1, 1),
        padding=[dp(4), dp(12), dp(4), dp(6)],
        spacing=dp(0),
    )
    text_col.add_widget(make_label(title, style="title", palette=palette, shorten=True))
    if subtitle:
        text_col.add_widget(
            make_label(
                subtitle,
                style="small",
                color_key="muted",
                palette=palette,
                shorten=True,
            )
        )
    row.add_widget(text_col)
    if right is not None:
        anchor = AnchorLayout(
            anchor_x="center", anchor_y="center", size_hint=(None, 1), width=dp(46)
        )
        anchor.add_widget(right)
        row.add_widget(anchor)
    return row


def empty_state(palette, icon: str, title: str, message: str, action_text: str = "", action=None):
    box = BoxLayout(
        orientation="vertical",
        size_hint_y=None,
        padding=[dp(16), dp(48), dp(16), dp(16)],
        spacing=dp(10),
    )
    badge_anchor = AnchorLayout(
        anchor_x="center", anchor_y="center", size_hint_y=None, height=dp(74)
    )
    badge_anchor.add_widget(
        IconBadge(
            icon=icon,
            color_key="primary",
            palette=palette,
            badge_size=dp(62),
            icon_size=sp(29),
        )
    )
    box.add_widget(badge_anchor)
    box.add_widget(
        make_label(title, style="subheading", palette=palette, halign="center")
    )
    box.add_widget(
        make_label(
            message,
            style="small",
            color_key="muted",
            palette=palette,
            halign="center",
        )
    )
    if action_text and action:
        btn = primary_button(action_text, action, palette=palette)
        btn.size_hint_x = 0.7
        btn.pos_hint = {"center_x": 0.5}
        box.add_widget(btn)
    return box
