"""Palettes de couleurs (sombre par défaut, clair en option)."""

from __future__ import annotations

from kivy.event import EventDispatcher
from kivy.properties import ListProperty, StringProperty

PALETTE_KEYS = (
    "bg",
    "surface",
    "card",
    "card_alt",
    "border",
    "text",
    "muted",
    "faint",
    "primary",
    "primary_dark",
    "accent",
    "success",
    "warning",
    "error",
    "input_bg",
    "nav_bg",
    "button_text",
)

_HEX = {
    "dark": {
        "bg": "#070B14",
        "surface": "#0E1626",
        "card": "#131E32",
        "card_alt": "#1A2942",
        "border": "#263655",
        "text": "#F4F7FF",
        "muted": "#A9B7D0",
        "faint": "#6F7F9E",
        "primary": "#7C5CFF",
        "primary_dark": "#5B3FE0",
        "accent": "#2EA8FF",
        "success": "#34D399",
        "warning": "#F5B84B",
        "error": "#FF5C7A",
        "input_bg": "#0D1524",
        "nav_bg": "#0A1120",
        "button_text": "#FFFFFF",
    },
    "light": {
        "bg": "#F3F5FB",
        "surface": "#FFFFFF",
        "card": "#FFFFFF",
        "card_alt": "#EDF1FA",
        "border": "#D8E0F0",
        "text": "#111827",
        "muted": "#475467",
        "faint": "#8B97AD",
        "primary": "#5B3FE0",
        "primary_dark": "#4529C4",
        "accent": "#0B7FD4",
        "success": "#0E9F6E",
        "warning": "#B7791F",
        "error": "#D92D4B",
        "input_bg": "#F7F9FE",
        "nav_bg": "#FFFFFF",
        "button_text": "#FFFFFF",
    },
}


def rgba(hex_color: str, alpha: float = 1.0) -> list[float]:
    value = hex_color.lstrip("#")
    return [
        int(value[0:2], 16) / 255.0,
        int(value[2:4], 16) / 255.0,
        int(value[4:6], 16) / 255.0,
        float(alpha),
    ]


class Palette(EventDispatcher):
    mode = StringProperty("dark")
    bg = ListProperty([0.03, 0.04, 0.08, 1])
    surface = ListProperty([0.05, 0.08, 0.15, 1])
    card = ListProperty([0.07, 0.12, 0.20, 1])
    card_alt = ListProperty([0.10, 0.16, 0.26, 1])
    border = ListProperty([0.15, 0.21, 0.33, 1])
    text = ListProperty([0.96, 0.97, 1.0, 1])
    muted = ListProperty([0.66, 0.72, 0.82, 1])
    faint = ListProperty([0.44, 0.50, 0.62, 1])
    primary = ListProperty([0.49, 0.36, 1.0, 1])
    primary_dark = ListProperty([0.36, 0.25, 0.88, 1])
    accent = ListProperty([0.18, 0.66, 1.0, 1])
    success = ListProperty([0.20, 0.83, 0.60, 1])
    warning = ListProperty([0.96, 0.72, 0.29, 1])
    error = ListProperty([1.0, 0.36, 0.48, 1])
    input_bg = ListProperty([0.05, 0.08, 0.14, 1])
    nav_bg = ListProperty([0.04, 0.07, 0.13, 1])
    button_text = ListProperty([1.0, 1.0, 1.0, 1])

    def __init__(self, mode: str = "dark", **kwargs):
        super().__init__(**kwargs)
        self.set_mode(mode, notify=False)

    def set_mode(self, mode: str, notify: bool = True) -> None:
        chosen = "light" if mode == "light" else "dark"
        colors = {key: rgba(value) for key, value in _HEX[chosen].items()}
        for key in PALETTE_KEYS:
            self.property(key).set(self, colors[key])
        self.mode = chosen

    def toggle(self) -> str:
        self.set_mode("light" if self.mode == "dark" else "dark")
        return self.mode

    def get(self, key: str, default=None):
        if key in PALETTE_KEYS:
            return getattr(self, key)
        return default

    def __getitem__(self, key: str):
        if key not in PALETTE_KEYS:
            raise KeyError(key)
        return list(getattr(self, key))
