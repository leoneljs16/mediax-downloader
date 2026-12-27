"""Composants d'interface réutilisables (style MediaX)."""

from __future__ import annotations

import weakref

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from kivymd.uix.button import (
    MDFillRoundFlatButton,
    MDFillRoundFlatIconButton,
    MDFlatButton,
    MDIconButton,
    MDRoundFlatIconButton,
)
from kivymd.uix.dialog import MDDialog
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.snackbar import MDSnackbar

from .palette import PALETTE_KEYS

FONT_STYLES = {
    "hero": (sp(26), True),
    "title": (sp(22), True),
    "heading": (sp(18), True),
    "subheading": (sp(15), True),
    "body": (sp(14), False),
    "body_bold": (sp(14), True),
    "small": (sp(12), False),
    "small_bold": (sp(12), True),
    "tiny": (sp(11), False),
}


def get_palette(palette=None):
    if palette is not None:
        return palette
    app = App.get_running_app()
    if app is not None and getattr(app, "palette", None) is not None:
        return app.palette
    return None


def watch_palette(owner, callback, palette=None, keys=None):
    """Abonne un widget à des changements de palette sans le retenir en vie."""
    palette = get_palette(palette)
    if palette is None:
        return
    ref = weakref.ref(owner)

    def _handler(palette_obj, prop, value):
        obj = ref()
        if obj is None:
            try:
                palette_obj.unbind(**{prop: _handler})
            except Exception:
                pass
            return
        try:
            callback(obj, palette_obj)
        except Exception:
            pass

    for key in keys or PALETTE_KEYS:
        if not isinstance(key, str) or key not in PALETTE_KEYS:
            continue
        palette.bind(**{key: (lambda inst, val, k=key: _handler(inst, k, val))})
    callback(owner, palette)


def bind_color_weak(owner, prop_name, palette, key):
    palette = get_palette(palette)

    def _apply(obj, palette_obj):
        try:
            setattr(obj, prop_name, list(palette_obj[key]))
        except Exception:
            pass

    watch_palette(owner, _apply, palette, keys=[key])


def with_alpha(color, alpha: float):
    return [color[0], color[1], color[2], alpha]


class Surface(MDBoxLayout):
    """Conteneur arrondi avec fond et bordure pilotés par la palette."""

    bg_key = StringProperty("card", allownone=True)
    border_key = StringProperty("border", allownone=True)
    has_border = BooleanProperty(True)
    corner_radius = NumericProperty(dp(18))
    border_width = NumericProperty(dp(1))
    palette = ObjectProperty(None, allownone=True)
    bg_color = ListProperty([0, 0, 0, 0])
    border_color = ListProperty([1, 1, 1, 0])

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("adaptive_height", True)
        kwargs.setdefault("padding", dp(16))
        kwargs.setdefault("spacing", dp(10))
        super().__init__(**kwargs)
        with self.canvas.before:
            self._bg_color = Color(0, 0, 0, 0)
            self._bg_rect = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[self.corner_radius] * 4
            )
        with self.canvas.after:
            self._bd_color = Color(1, 1, 1, 0)
            self._bd_rect = Line(width=self.border_width)
        self.bind(
            pos=self._update_geometry,
            size=self._update_geometry,
            corner_radius=self._update_geometry,
            border_width=self._update_geometry,
            has_border=self._update_geometry,
            bg_color=self._update_colors,
            border_color=self._update_colors,
        )
        self._update_geometry()
        self._update_colors()
        self._sync_palette()

    def _sync_palette(self):
        palette = get_palette(self.palette)
        if palette is None:
            return
        self.palette = palette

        def _apply(obj, palette_obj):
            obj.bg_color = (
                list(palette_obj[obj.bg_key]) if obj.bg_key else [0, 0, 0, 0]
            )
            obj.border_color = (
                list(palette_obj[obj.border_key])
                if obj.has_border and obj.border_key
                else [0, 0, 0, 0]
            )

        watch_palette(self, _apply, palette, keys=[self.bg_key, self.border_key])
        self.bind(bg_key=self._on_keys_changed, border_key=self._on_keys_changed)

    def _on_keys_changed(self, *_):
        palette = get_palette(self.palette)
        if palette is not None:
            self.bg_color = (
                list(palette[self.bg_key]) if self.bg_key else [0, 0, 0, 0]
            )
            self.border_color = (
                list(palette[self.border_key])
                if self.has_border and self.border_key
                else [0, 0, 0, 0]
            )

    def _update_geometry(self, *_):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        self._bg_rect.radius = [self.corner_radius] * 4
        self._bd_rect.width = self.border_width if self.has_border else 0.01
        self._bd_rect.rounded_rectangle = (
            self.x,
            self.y,
            self.width,
            self.height,
            self.corner_radius,
        )

    def _update_colors(self, *_):
        self._bg_color.rgba = self.bg_color
        self._bd_color.rgba = self.border_color


class ClickableSurface(ButtonBehavior, Surface):
    """Surface cliquable (remplace MDCard qui n'est pas cliquable en 1.2)."""

    press_opacity = NumericProperty(0.8)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(on_press=self._on_pressed, on_release=self._on_released)

    def _on_pressed(self, *_):
        self.opacity = self.press_opacity

    def _on_released(self, *_):
        self.opacity = 1.0


class IconBadge(AnchorLayout):
    icon = StringProperty("download")
    color_key = StringProperty("primary")
    palette = ObjectProperty(None, allownone=True)
    badge_size = NumericProperty(dp(46))
    icon_size = NumericProperty(sp(23))
    bg_color = ListProperty([0, 0, 0, 0])
    icon_color = ListProperty([1, 1, 1, 1])

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (self.badge_size, self.badge_size))
        icon = kwargs.pop("icon", None)
        if icon:
            kwargs["icon"] = icon
        super().__init__(**kwargs)
        self.size = (self.badge_size, self.badge_size)
        with self.canvas.before:
            self._badge_color = Color(0, 0, 0, 0)
            self._badge_rect = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[dp(14)] * 4
            )
        self._icon_widget = MDIcon(
            icon=self.icon,
            theme_text_color="Custom",
            text_color=[1, 1, 1, 1],
            font_size=self.icon_size,
        )
        self.add_widget(self._icon_widget)
        self.bind(
            pos=self._update_geometry,
            size=self._update_geometry,
            badge_size=self._update_geometry,
            icon=self._update_icon,
        )
        self._update_geometry()
        self._sync_palette()

    def _sync_palette(self):
        palette = get_palette(self.palette)
        if palette is None:
            return
        self.palette = palette

        def _apply(obj, palette_obj):
            base = palette_obj[obj.color_key]
            obj.bg_color = with_alpha(base, 0.18 if palette_obj.mode == "dark" else 0.12)
            obj.icon_color = list(base)
            obj._icon_widget.text_color = list(base)
            obj._badge_color.rgba = obj.bg_color

        watch_palette(self, _apply, palette, keys=[self.color_key])

    def _update_geometry(self, *_):
        self.size = (self.badge_size, self.badge_size)
        self._badge_rect.pos = self.pos
        self._badge_rect.size = self.size
        self._badge_rect.radius = [dp(14)] * 4
        self._badge_color.rgba = self.bg_color

    def _update_icon(self, *_):
        self._icon_widget.icon = self.icon


class MXProgressBar(BoxLayout):
    """Barre de progression arrondie simple et légère."""

    ratio = NumericProperty(0.0)
    track_color = ListProperty([0.1, 0.15, 0.25, 1])
    fill_color = ListProperty([0.49, 0.36, 1.0, 1])
    palette = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(6))
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, ratio=self._redraw)
        self._sync_palette()

    def _sync_palette(self):
        palette = get_palette(self.palette)
        if palette is None:
            return
        self.palette = palette

        def _apply(obj, palette_obj):
            obj.track_color = list(palette_obj["card_alt"])
            obj.fill_color = list(palette_obj["primary"])
            obj._redraw()

        watch_palette(self, _apply, palette, keys=["card_alt", "primary"])

    def _redraw(self, *_):
        self.canvas.clear()
        ratio = max(0.0, min(1.0, float(self.ratio or 0.0)))
        radius = self.height / 2.0
        with self.canvas:
            Color(rgba=self.track_color)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[radius] * 4)
            if ratio > 0:
                width = max(self.height, self.width * ratio)
                Color(rgba=self.fill_color)
                RoundedRectangle(
                    pos=self.pos, size=(width, self.height), radius=[radius] * 4
                )


def make_label(
    text: str = "",
    style: str = "body",
    color_key: str = "text",
    palette=None,
    bold=None,
    halign: str = "left",
    **kwargs,
) -> MDLabel:
    palette = get_palette(palette)
    font_size, is_bold = FONT_STYLES.get(style, FONT_STYLES["body"])
    if bold is not None:
        is_bold = bold
    kwargs.setdefault("adaptive_height", True)
    kwargs.setdefault("halign", halign)
    kwargs.setdefault("valign", "center")
    target_size = kwargs.pop("font_size", font_size)
    label = MDLabel(
        text=text,
        bold=is_bold,
        theme_text_color="Custom",
        text_color=list(palette[color_key]) if palette else [1, 1, 1, 1],
        **kwargs,
    )
    label.font_size = target_size
    bind_color_weak(label, "text_color", palette, color_key)
    return label


def make_icon(
    icon: str,
    color_key: str = "muted",
    palette=None,
    size: float = sp(20),
    **kwargs,
) -> MDIcon:
    palette = get_palette(palette)
    kwargs.setdefault("size_hint", (None, None))
    kwargs.setdefault("size", (size * 1.5, size * 1.5))
    icon_widget = MDIcon(
        icon=icon,
        font_size=size,
        theme_text_color="Custom",
        text_color=list(palette[color_key]) if palette else [1, 1, 1, 1],
        **kwargs,
    )
    bind_color_weak(icon_widget, "text_color", palette, color_key)
    return icon_widget


def _style_button(button, palette, bg_key=None, text_key="primary", line_key="border"):
    if bg_key:
        bind_color_weak(button, "md_bg_color", palette, bg_key)
    else:
        button.md_bg_color = [0, 0, 0, 0]
    button.theme_text_color = "Custom"
    bind_color_weak(button, "text_color", palette, text_key)
    if hasattr(button, "line_color"):
        bind_color_weak(button, "line_color", palette, line_key)
    return button


def primary_button(text: str, on_release=None, icon: str = "", palette=None, **kwargs):
    palette = get_palette(palette)
    kwargs.setdefault("size_hint_y", None)
    kwargs.setdefault("height", dp(46))
    kwargs.setdefault("font_size", sp(14))
    if icon:
        button = MDFillRoundFlatIconButton(text=text, icon=icon, **kwargs)
    else:
        button = MDFillRoundFlatButton(text=text, **kwargs)
    _style_button(button, palette, bg_key="primary", text_key="button_text")
    if on_release:
        button.bind(on_release=on_release)
    return button


def ghost_button(
    text: str,
    on_release=None,
    icon: str = "",
    palette=None,
    color_key: str = "primary",
    **kwargs,
):
    palette = get_palette(palette)
    kwargs.setdefault("size_hint_y", None)
    kwargs.setdefault("height", dp(42))
    kwargs.setdefault("font_size", sp(13))
    if icon:
        button = MDRoundFlatIconButton(text=text, icon=icon, **kwargs)
    else:
        button = MDFlatButton(text=text, **kwargs)
    _style_button(button, palette, bg_key=None, text_key=color_key)
    if on_release:
        button.bind(on_release=on_release)
    return button


def icon_button(icon: str, on_release=None, palette=None, color_key="muted", **kwargs):
    palette = get_palette(palette)
    button = MDIconButton(icon=icon, **kwargs)
    _style_button(button, palette, bg_key=None, text_key=color_key)
    if on_release:
        button.bind(on_release=on_release)
    return button


def make_switch(active: bool = False, on_change=None, palette=None, **kwargs):
    from kivymd.uix.selectioncontrol import MDSwitch

    palette = get_palette(palette)
    switch = MDSwitch(**kwargs)
    switch.thumb_color_active = list(palette["primary"])
    switch.thumb_color_inactive = list(palette["muted"])
    switch.track_color_active = with_alpha(palette["primary"], 0.55)
    switch.track_color_inactive = list(palette["card_alt"])
    switch.active = bool(active)
    if on_change:
        switch.bind(active=on_change)
    return switch


def show_snackbar(text: str, duration: float = 2.8, palette=None):
    palette = get_palette(palette)
    app = App.get_running_app()
    previous = getattr(app, "_active_snackbar", None) if app else None
    if previous is not None:
        try:
            previous.dismiss()
        except Exception:
            pass
    label = MDLabel(
        text=str(text),
        font_size=sp(13),
        theme_text_color="Custom",
        text_color=list(palette["text"]),
        adaptive_height=True,
    )
    snackbar = MDSnackbar(label, duration=duration)
    try:
        snackbar.md_bg_color = list(palette["surface"])
    except Exception:
        pass
    if app is not None:
        app._active_snackbar = snackbar
    snackbar.open()
    return snackbar


def _dialog_button(text: str, on_release, palette, color_key: str):
    button = MDFlatButton(text=text, font_size=sp(13))
    button.theme_text_color = "Custom"
    button.text_color = list(palette[color_key])
    button.bind(on_release=on_release)
    return button


def confirm_dialog(
    title: str,
    message: str,
    on_confirm,
    confirm_text: str = "Confirmer",
    cancel_text: str = "Annuler",
    danger: bool = True,
    palette=None,
):
    palette = get_palette(palette)
    content = MDBoxLayout(
        orientation="vertical",
        spacing=dp(10),
        adaptive_height=True,
        padding=[dp(4), dp(8), dp(4), 0],
    )
    content.add_widget(make_label(title, style="subheading", palette=palette))
    content.add_widget(
        make_label(message, style="small", color_key="muted", palette=palette)
    )
    dialog = MDDialog(type="custom", content_cls=content, auto_dismiss=False)
    try:
        dialog.md_bg_color = list(palette["surface"])
    except Exception:
        pass

    def _confirm(*_):
        try:
            dialog.dismiss()
        finally:
            if on_confirm:
                Clock.schedule_once(lambda *_: on_confirm(), 0)

    def _cancel(*_):
        dialog.dismiss()

    dialog.buttons = [
        _dialog_button(cancel_text, _cancel, palette, "muted"),
        _dialog_button(confirm_text, _confirm, palette, "error" if danger else "primary"),
    ]
    dialog.open()
    return dialog


def info_dialog(title: str, message: str, close_text: str = "Fermer", palette=None):
    palette = get_palette(palette)
    content = MDBoxLayout(
        orientation="vertical",
        spacing=dp(10),
        adaptive_height=True,
        padding=[dp(4), dp(8), dp(4), 0],
    )
    content.add_widget(make_label(title, style="subheading", palette=palette))
    content.add_widget(
        make_label(message, style="small", color_key="muted", palette=palette)
    )
    dialog = MDDialog(type="custom", content_cls=content, auto_dismiss=True)
    try:
        dialog.md_bg_color = list(palette["surface"])
    except Exception:
        pass
    dialog.buttons = [
        _dialog_button(close_text, lambda *_: dialog.dismiss(), palette, "primary")
    ]
    dialog.open()
    return dialog


def divider(palette=None, height: float = dp(1)):
    palette = get_palette(palette)
    bar = BoxLayout(size_hint_y=None, height=height)
    with bar.canvas.before:
        bar._color = Color(*palette["border"])
        bar._rect = RoundedRectangle(pos=bar.pos, size=bar.size, radius=[0, 0, 0, 0])
    bar.bind(
        pos=lambda *_: setattr(bar._rect, "pos", bar.pos),
        size=lambda *_: setattr(bar._rect, "size", bar.size),
    )

    def _apply(obj, palette_obj):
        obj._color.rgba = palette_obj["border"]

    watch_palette(bar, _apply, palette, keys=["border"])
    return bar


def style_text_field(field, palette=None, **kwargs):
    """Applique les couleurs de la palette à un MDTextField."""
    palette = get_palette(palette)
    field.mode = kwargs.pop("mode", "fill")
    field.font_size = kwargs.pop("font_size", sp(14))
    for key, value in kwargs.items():
        try:
            setattr(field, key, value)
        except Exception:
            pass

    def _apply(obj, palette_obj):
        for prop, key in (
            ("fill_color_normal", "input_bg"),
            ("fill_color_focus", "input_bg"),
            ("line_color_normal", "border"),
            ("line_color_focus", "primary"),
            ("hint_text_color_normal", "muted"),
            ("hint_text_color_focus", "faint"),
            ("text_color_normal", "text"),
            ("text_color_focus", "text"),
            ("helper_text_color_normal", "error"),
            ("helper_text_color_focus", "error"),
            ("error_color", "error"),
        ):
            try:
                setattr(obj, prop, list(palette_obj[key]))
            except Exception:
                pass

    watch_palette(
        field,
        _apply,
        palette,
        keys=[
            "input_bg",
            "border",
            "primary",
            "muted",
            "faint",
            "text",
            "error",
        ],
    )
    return field
