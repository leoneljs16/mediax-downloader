"""Fonctions utilitaires pures (formatage, dates, statuts) sans dépendance UI."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

ACTIVE_STATUSES = ("queued", "downloading", "finalizing")
TERMINAL_STATUSES = ("completed", "error", "canceled", "interrupted")

_STATUS_LABELS = {
    "queued": "En attente",
    "downloading": "Téléchargement",
    "finalizing": "Vérification",
    "completed": "Terminé",
    "error": "Échec",
    "canceled": "Annulé",
    "interrupted": "Interrompu",
}

_STATUS_SHORT_LABELS = {
    "queued": "En attente",
    "downloading": "En cours",
    "finalizing": "Vérif.",
    "completed": "Terminé",
    "error": "Échec",
    "canceled": "Annulé",
    "interrupted": "Interrompu",
}

_STATUS_COLOR_KEYS = {
    "queued": "muted",
    "downloading": "accent",
    "finalizing": "accent",
    "completed": "success",
    "error": "error",
    "canceled": "muted",
    "interrupted": "warning",
}


def format_bytes(size: Optional[float]) -> str:
    """Formate une taille en octets à la française (ex. « 12,4 Mo »)."""
    if size is None:
        return "Taille inconnue"
    try:
        value = float(size)
    except (TypeError, ValueError):
        return "Taille inconnue"
    if value < 0:
        value = 0.0
    units = ("o", "Ko", "Mo", "Go", "To")
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024.0
        index += 1
    if index == 0:
        return f"{int(round(value))} o"
    if value >= 100 or abs(value - round(value)) < 0.05:
        text = f"{value:.0f}"
    else:
        text = f"{value:.1f}".replace(".", ",")
    return f"{text} {units[index]}"


def format_speed(bytes_per_second: Optional[float]) -> str:
    """Formate une vitesse de téléchargement (ex. « 1,2 Mo/s »)."""
    if not bytes_per_second or bytes_per_second <= 0:
        return ""
    return f"{format_bytes(bytes_per_second)}/s"


def format_duration(seconds: Optional[float]) -> str:
    """Formate une durée en mm:ss ou h:mm:ss."""
    if seconds is None:
        return ""
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return ""
    if total < 0:
        return ""
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_eta(seconds: Optional[float]) -> str:
    """Formate un temps restant estimé."""
    if seconds is None:
        return ""
    try:
        total = int(max(0, round(float(seconds))))
    except (TypeError, ValueError):
        return ""
    if total < 60:
        return f"{total} s"
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes} min {secs:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def format_percent(progress: Optional[float]) -> str:
    """Formate un pourcentage entier borné entre 0 et 100 %."""
    try:
        value = float(progress or 0)
    except (TypeError, ValueError):
        value = 0.0
    value = max(0.0, min(100.0, value))
    return f"{int(round(value))} %"


def format_date(timestamp: Optional[float]) -> str:
    """Formate un horodatage en date française jj/mm/aaaa."""
    if not timestamp:
        return ""
    try:
        return datetime.fromtimestamp(float(timestamp)).strftime("%d/%m/%Y")
    except (TypeError, ValueError, OSError):
        return ""


def date_bucket(timestamp: float, now: Optional[float] = None) -> str:
    """Classe une date dans un groupe lisible pour la bibliothèque."""
    try:
        moment = datetime.fromtimestamp(float(timestamp)).date()
    except (TypeError, ValueError, OSError):
        return "Date inconnue"
    today = (
        datetime.fromtimestamp(float(now)).date()
        if now is not None
        else datetime.now().date()
    )
    if moment == today:
        return "Aujourd'hui"
    if moment == today - timedelta(days=1):
        return "Hier"
    if today - timedelta(days=7) < moment < today:
        return "7 derniers jours"
    if moment.year == today.year:
        return moment.strftime("%d/%m")
    return moment.strftime("%d/%m/%Y")


def status_label(status: str) -> str:
    return _STATUS_LABELS.get(status, "Inconnu")


def status_short_label(status: str) -> str:
    return _STATUS_SHORT_LABELS.get(status, "Inconnu")


def status_color_key(status: str) -> str:
    return _STATUS_COLOR_KEYS.get(status, "muted")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def truncate(text: str, max_length: int = 200) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= max_length:
        return text
    return text[: max_length - 1].rstrip() + "…"
