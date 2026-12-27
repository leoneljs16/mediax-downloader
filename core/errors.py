"""Erreurs applicatives et traduction des erreurs techniques en français."""

from __future__ import annotations

import socket
from typing import Optional


class AnalysisError(Exception):
    """Erreur d'analyse présentable à l'utilisateur."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class DownloadCancelled(Exception):
    """Signal interne utilisé pour interrompre un téléchargement proprement."""


ERROR_MESSAGES = {
    "drm": (
        "Ce contenu est protégé par DRM. MediaX ne contourne pas les "
        "protections numériques."
    ),
    "bot": (
        "La plateforme demande une vérification anti-robot. MediaX ne "
        "contourne pas ces protections. Ouvrez le contenu sur la plateforme "
        "officielle."
    ),
    "restricted": (
        "Ce contenu est privé, réservé aux membres ou nécessite une "
        "connexion. MediaX ne contourne aucune restriction d'accès."
    ),
    "age": (
        "Ce contenu est soumis à une restriction d'âge. MediaX ne contourne "
        "pas cette restriction."
    ),
    "region": "Ce contenu n'est pas disponible dans votre région.",
    "unsupported": "Ce type de lien n'est pas pris en charge par l'analyseur.",
    "no_formats": (
        "Aucun format téléchargeable compatible n'a été trouvé pour ce "
        "contenu."
    ),
    "live": "Les diffusions en direct ne sont pas prises en charge.",
    "unavailable": (
        "Ce contenu n'est pas disponible (supprimé, retiré ou introuvable)."
    ),
    "blocked": (
        "La plateforme limite ou bloque l'accès pour le moment. Réessayez "
        "plus tard ou ouvrez le contenu sur la plateforme officielle."
    ),
    "network": (
        "Impossible de joindre la plateforme. Vérifiez votre connexion "
        "Internet puis réessayez."
    ),
    "dependency": (
        "Le moteur d'analyse n'est pas disponible sur cet appareil."
    ),
    "download_failed": (
        "Le téléchargement a échoué. Vérifiez votre connexion puis réessayez."
    ),
    "unknown": (
        "L'analyse a échoué. Le contenu est peut-être indisponible ou protégé."
    ),
}


def friendly_message(code: str) -> str:
    return ERROR_MESSAGES.get(code, ERROR_MESSAGES["unknown"])


# L'ordre des règles est important : les cas les plus spécifiques d'abord.
_RULES = (
    ("drm", (
        "drm", "digital rights management", "protected by drm", "widevine",
        "fairplay", "playready", "drm-protected",
    )),
    ("bot", (
        "not a bot", "not a robot", "captcha", "anti-bot", "anti robot",
        "confirm you're not", "confirm you’re not",
    )),
    ("age", (
        "age-restricted", "age restricted", "confirm your age",
        "age verification", "inappropriate for some users", "age gate",
    )),
    ("region", (
        "not available in your country", "not available in your region",
        "not available from your location", "unavailable in your country",
        "blocked it in your country", "geo-restricted", "geo restricted",
        "not available in your country",
        "not made this video available in your country",
        "not available in your region", "not available in your country",
    )),
    ("unsupported", (
        "unsupported url", "no suitable extractor",
        "is not a valid url", "not a valid url",
    )),
    ("no_formats", (
        "no video formats found", "requested format is not available",
        "no formats found", "no downloadable format",
    )),
    ("live", (
        "is live", "live event", "this live", "is currently live",
        "premieres", "live stream is",
    )),
    ("restricted", (
        "private video", "this video is private", "login required",
        "log in", "sign in", "signin", "members-only", "members only",
        "join this channel", "subscription required", "subscriber only",
        "subscribers only", "requires authentication", "authentication",
        "cookies", "cookie", "account", "access denied", "unauthorized",
        "401", "private account", "private profile", "this post is private",
    )),
    ("unavailable", (
        "video unavailable", "this video is unavailable", "not available",
        "removed", "deleted", "does not exist", "404", "not found",
        "terminated", "no longer available", "content isn't available",
        "content is not available", "this post is unavailable",
        "this tweet is unavailable", "page not found",
    )),
    ("blocked", (
        "403", "forbidden", "429", "too many requests", "rate limit",
        "rate-limit", "blocked", "access forbidden",
    )),
    ("network", (
        "timed out", "timeout", "connection", "network", "unable to download webpage",
        "failed to resolve", "name or service not known", "temporary failure",
        "ssl", "certificate", "remote end closed", "eof occurred",
        "broken pipe", "urlopen error", "getaddrinfo", "no route to host",
        "network is unreachable", "nodename nor servname",
    )),
)


def _exception_text(exc: BaseException) -> str:
    parts = []
    current: Optional[BaseException] = exc
    seen = set()
    depth = 0
    while current is not None and depth < 6 and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        parts.append(type(current).__name__)
        cause = getattr(current, "__cause__", None) or getattr(
            current, "__context__", None
        )
        current = cause
        depth += 1
    return " ".join(parts).lower()


def classify_exception(exc: BaseException) -> tuple[str, str]:
    """Traduit une exception en (code, message français)."""
    if isinstance(exc, AnalysisError):
        return exc.code, exc.message
    if isinstance(exc, (TimeoutError, socket.timeout, ConnectionError)):
        return "network", friendly_message("network")

    text = _exception_text(exc)
    for code, needles in _RULES:
        for needle in needles:
            if needle in text:
                return code, friendly_message(code)

    if isinstance(exc, OSError):
        return "network", friendly_message("network")
    return "unknown", friendly_message("unknown")
