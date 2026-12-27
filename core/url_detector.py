"""Validation des liens et détection de la plateforme d'origine."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

MAX_URL_LENGTH = 2048

_SUPPORTED_NAMES = (
    "YouTube, Facebook, TikTok, Instagram, X (Twitter), Pinterest, Reddit, "
    "Vimeo et Telegram"
)


@dataclass(frozen=True)
class Platform:
    key: str
    name: str
    icon: str
    color: str
    domains: tuple[str, ...]


PLATFORMS: tuple[Platform, ...] = (
    Platform(
        "youtube",
        "YouTube",
        "youtube",
        "#FF4D4D",
        ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    ),
    Platform(
        "facebook",
        "Facebook",
        "facebook",
        "#4C8DFF",
        ("facebook.com", "fb.watch", "fb.com"),
    ),
    Platform(
        "tiktok",
        "TikTok",
        "music-note",
        "#22D3EE",
        ("tiktok.com",),
    ),
    Platform(
        "instagram",
        "Instagram",
        "instagram",
        "#E1306C",
        ("instagram.com", "instagr.am"),
    ),
    Platform(
        "x",
        "X (Twitter)",
        "twitter",
        "#E5E7EB",
        ("x.com", "twitter.com", "t.co"),
    ),
    Platform(
        "pinterest",
        "Pinterest",
        "pinterest",
        "#E60023",
        ("pinterest.com", "pinterest.fr", "pinterest.co.uk", "pin.it"),
    ),
    Platform(
        "reddit",
        "Reddit",
        "reddit",
        "#FF6314",
        ("reddit.com", "redd.it"),
    ),
    Platform(
        "vimeo",
        "Vimeo",
        "vimeo",
        "#19B7EA",
        ("vimeo.com",),
    ),
    Platform(
        "telegram",
        "Telegram",
        "send",
        "#2AABEE",
        ("t.me", "telegram.me", "telegram.dog"),
    ),
)

_BY_KEY = {platform.key: platform for platform in PLATFORMS}
_BY_DOMAIN = {
    domain: platform for platform in PLATFORMS for domain in platform.domains
}
_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_DOMAIN_ONLY_RE = re.compile(
    r"^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d{1,5})?(?:/[^\s<>\"']*)?$",
    re.IGNORECASE,
)
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


@dataclass
class Detection:
    valid: bool
    url: str
    platform: Optional[Platform]
    code: str
    message: str


def supported_platforms() -> tuple[Platform, ...]:
    return PLATFORMS


def platform_by_key(key: str) -> Optional[Platform]:
    return _BY_KEY.get(key)


def get_platform(key: str) -> Platform:
    """Retourne une plateforme connue ou une plateforme de repli neutre."""
    return _BY_KEY.get(key) or Platform(
        key or "unknown", key or "Plateforme", "link-variant", "#7C5CFF", ()
    )


def detect_platform(url: str) -> Optional[Platform]:
    """Détecte la plateforme à partir du nom d'hôte (sous-domaines inclus)."""
    if not isinstance(url, str):
        return None
    try:
        host = (urlsplit(url.strip()).hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if not host:
        return None
    labels = host.split(".")
    for index in range(len(labels) - 1):
        candidate = ".".join(labels[index:])
        platform = _BY_DOMAIN.get(candidate)
        if platform is not None:
            return platform
    return None


def _clean_host(host: str) -> Optional[str]:
    host = (host or "").lower().rstrip(".")
    if not host or len(host) > 253:
        return None
    if "." not in host:
        return None
    if ".." in host or not _HOST_RE.match(host):
        return None
    return host


def _is_local_host(host: str) -> bool:
    if host == "localhost" or host.endswith((".local", ".localhost", ".internal")):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not address.is_global


def clean_url(raw: str) -> tuple[Optional[str], str, str]:
    """Nettoie et valide un lien. Retourne (url, code, message)."""
    if not isinstance(raw, str):
        return None, "empty", "Collez un lien vidéo pour commencer."
    text = raw.strip()
    if not text:
        return None, "empty", "Collez un lien vidéo pour commencer."

    match = _URL_RE.search(text)
    if match:
        candidate = match.group(0)
    elif _DOMAIN_ONLY_RE.match(text):
        candidate = "https://" + text
    else:
        return (
            None,
            "invalid_url",
            "Lien invalide. Exemple : https://www.youtube.com/watch?v=...",
        )

    candidate = candidate.rstrip(").,;:!?'\"»]}")
    if len(candidate) > MAX_URL_LENGTH:
        return (
            None,
            "too_long",
            "Le lien est trop long (2048 caractères maximum).",
        )

    try:
        parsed = urlsplit(candidate)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None, "invalid_url", "Lien invalide : adresse mal formée."

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return (
            None,
            "invalid_scheme",
            "Seuls les liens http et https sont acceptés.",
        )

    host = _clean_host(hostname or "")
    if host is None:
        return None, "invalid_url", "Lien invalide : nom de domaine incorrect."
    if _is_local_host(host):
        return (
            None,
            "local_address",
            "Les adresses locales ou privées ne sont pas prises en charge.",
        )
    if parsed.username is not None or parsed.password is not None:
        return (
            None,
            "credentials",
            "Les liens contenant des identifiants ne sont pas acceptés.",
        )

    if port is not None and not (1 <= port <= 65535):
        return None, "invalid_url", "Lien invalide : port incorrect."

    netloc = host if port is None else f"{host}:{port}"
    normalized = urlunsplit((scheme, netloc, parsed.path or "", parsed.query, ""))
    return normalized, "ok", ""


def detect(raw: str) -> Detection:
    """Valide le texte saisi et détecte sa plateforme."""
    url, code, message = clean_url(raw)
    if url is None:
        return Detection(False, "", None, code, message)

    platform = detect_platform(url)
    if platform is None:
        return Detection(
            False,
            url,
            None,
            "unsupported",
            "Plateforme non prise en charge. Plateformes compatibles : "
            f"{_SUPPORTED_NAMES}.",
        )
    return Detection(True, url, platform, "ok", "")
