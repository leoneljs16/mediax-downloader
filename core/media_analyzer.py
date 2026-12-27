"""Analyse d'un lien via yt-dlp, sans contournement des restrictions.

Seuls les formats déjà muxés (image + son dans un même fichier) ou audio seul
sont proposés : aucun post-traitement ffmpeg n'est requis sur l'appareil.
"""

from __future__ import annotations

import re
from typing import Optional

from .errors import AnalysisError, classify_exception, friendly_message
from .models import MediaFormat, MediaInfo
from .url_detector import detect_platform

try:  # pragma: no cover - dépend de l'environnement d'exécution
    import yt_dlp
except Exception:  # pragma: no cover
    yt_dlp = None


VIDEO_EXTS = {"mp4", "webm", "mkv", "mov", "m4v", "3gp", "flv"}
AUDIO_EXTS = {"m4a", "mp3", "opus", "ogg", "oga", "aac", "wav", "flac", "weba"}
_NAME_UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f]")


class _SilentLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass

    def critical(self, msg):
        pass


def ytdlp_available() -> bool:
    return yt_dlp is not None


def _to_int(value) -> Optional[int]:
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_float(value) -> Optional[float]:
    try:
        if value is None or isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def clean_title(title) -> str:
    text = _NAME_UNSAFE_RE.sub(" ", str(title or ""))
    text = " ".join(text.split()).strip()
    if not text:
        return "Contenu sans titre"
    if len(text) > 200:
        text = text[:199].rstrip() + "…"
    return text


def _format_label(kind: str, height: Optional[int], fps: Optional[float], ext: str) -> str:
    if kind == "video":
        if height:
            suffix = "60" if fps and fps >= 50 else ""
            return f"{height}p{suffix} • {ext.upper()}"
        return f"Vidéo • {ext.upper()}"
    return f"Audio {ext.upper()}"


def build_formats(
    info: dict, duration: Optional[int] = None
) -> tuple[list[MediaFormat], list[MediaFormat]]:
    """Construit les listes de formats vidéo (muxés) et audio (seuls)."""
    raw_formats = info.get("formats")
    if not isinstance(raw_formats, list) or not raw_formats:
        # Certains extracteurs renvoient un format unique directement dans info.
        if info.get("url") and info.get("ext"):
            raw_formats = [info]
        else:
            raw_formats = []

    duration_value = _to_float(duration if duration is not None else info.get("duration"))
    video_candidates: dict[tuple[int, str], MediaFormat] = {}
    audio_candidates: dict[str, MediaFormat] = {}

    for raw in raw_formats:
        if not isinstance(raw, dict):
            continue
        format_id = str(raw.get("format_id") or "").strip()
        if not format_id or format_id in ("best", "bestvideo", "bestaudio", "worst", "none"):
            continue
        if any(char in format_id for char in "+/,;"):
            continue
        if raw.get("url") is None and raw.get("fragments") is None:
            continue

        protocol = str(raw.get("protocol") or "").lower()
        if protocol and protocol not in ("http", "https"):
            # HLS/DASH ou protocoles nécessitant ffmpeg : ignorés.
            continue

        ext = str(raw.get("ext") or "").lower().lstrip(".")
        if not ext:
            continue

        vcodec = raw.get("vcodec")
        acodec = raw.get("acodec")
        vcodec_str = str(vcodec or "")
        acodec_str = str(acodec or "")
        height = _to_int(raw.get("height"))
        width = _to_int(raw.get("width"))
        fps = _to_float(raw.get("fps"))
        filesize = _to_int(raw.get("filesize")) or None
        filesize_approx = _to_int(raw.get("filesize_approx")) or None
        tbr = _to_float(raw.get("tbr"))
        abr = _to_float(raw.get("abr"))
        note = str(raw.get("format_note") or "").lower()
        resolution = str(raw.get("resolution") or "").lower()

        audio_only = (
            vcodec == "none"
            or "audio only" in resolution
            or "audio only" in note
        )
        video_only = (
            acodec == "none"
            or "video only" in resolution
            or "video only" in note
        )

        common = dict(
            format_id=format_id,
            ext=ext,
            height=height,
            width=width,
            fps=fps,
            filesize=filesize,
            filesize_approx=filesize_approx,
            tbr=tbr,
            abr=abr,
            vcodec=vcodec_str,
            acodec=acodec_str,
            duration_hint=duration_value,
        )

        if audio_only:
            if ext not in AUDIO_EXTS:
                continue
            if acodec == "none" and vcodec != "none":
                continue
            fmt = MediaFormat(
                kind="audio",
                label=_format_label("audio", None, None, ext),
                **common,
            )
            current = audio_candidates.get(ext)
            if current is None or _audio_score(fmt) > _audio_score(current):
                audio_candidates[ext] = fmt
        elif video_only:
            # Flux séparé : inutilisable sans fusion ffmpeg, donc ignoré.
            continue
        else:
            if ext not in VIDEO_EXTS:
                continue
            fmt = MediaFormat(
                kind="video",
                label=_format_label("video", height, fps, ext),
                **common,
            )
            key = (height or 0, ext)
            current = video_candidates.get(key)
            if current is None or _video_score(fmt) > _video_score(current):
                video_candidates[key] = fmt

    formats_video = sorted(
        video_candidates.values(),
        key=lambda f: (
            f.height or 0,
            1 if f.ext == "mp4" else 0,
            f.tbr or 0,
            f.filesize or f.filesize_approx or 0,
        ),
        reverse=True,
    )[:12]

    formats_audio = sorted(
        audio_candidates.values(),
        key=lambda f: (
            1 if f.ext == "m4a" else 0,
            f.abr or f.tbr or 0,
            f.filesize or f.filesize_approx or 0,
        ),
        reverse=True,
    )[:4]

    return formats_video, formats_audio


def _video_score(fmt: MediaFormat) -> tuple[float, float]:
    return (
        fmt.tbr or 0.0,
        float(fmt.filesize or fmt.filesize_approx or 0),
    )


def _audio_score(fmt: MediaFormat) -> tuple[float, float]:
    return (
        fmt.abr or fmt.tbr or 0.0,
        float(fmt.filesize or fmt.filesize_approx or 0),
    )


def _analysis_options() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _SilentLogger(),
        "skip_download": True,
        "noplaylist": True,
        "playlist_items": "1",
        "socket_timeout": 20,
        "retries": 2,
        "extractor_retries": 1,
        "geo_bypass": False,
        "nocheckcertificate": False,
        "consoletitle": False,
    }


def analyze_url(
    url: str,
    platform_key: Optional[str] = None,
    *,
    ydl_factory=None,
    options: Optional[dict] = None,
) -> MediaInfo:
    """Analyse un lien et retourne les informations et formats autorisés."""
    if ydl_factory is None and yt_dlp is None:
        raise AnalysisError("dependency", friendly_message("dependency"))

    opts = _analysis_options()
    if options:
        opts.update(options)

    try:
        if ydl_factory is not None:
            with ydl_factory(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        else:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
    except AnalysisError:
        raise
    except Exception as exc:
        code, message = classify_exception(exc)
        raise AnalysisError(code, message) from exc

    if not isinstance(info, dict):
        raise AnalysisError("unavailable", friendly_message("unavailable"))

    playlist_item = False
    if info.get("_type") in ("playlist", "multi_video") or (
        info.get("entries") is not None and not info.get("formats")
    ):
        first = None
        try:
            for entry in info.get("entries") or []:
                if isinstance(entry, dict):
                    first = entry
                    break
        except Exception:
            first = None
        if first is None:
            raise AnalysisError("unavailable", friendly_message("unavailable"))
        info = first
        playlist_item = True

    if info.get("is_live") or str(info.get("live_status") or "").lower() in (
        "is_live",
        "is_upcoming",
    ):
        raise AnalysisError("live", friendly_message("live"))

    title = clean_title(info.get("title") or info.get("fulltitle") or info.get("alt_title"))
    uploader = " ".join(
        str(
            info.get("uploader")
            or info.get("channel")
            or info.get("creator")
            or info.get("uploader_id")
            or ""
        ).split()
    )[:120]
    duration = _to_int(info.get("duration"))
    if duration is not None and duration <= 0:
        duration = None

    webpage_url = str(info.get("webpage_url") or url)
    if not webpage_url.lower().startswith(("http://", "https://")):
        webpage_url = url

    thumbnail = ""
    thumb = info.get("thumbnail")
    if isinstance(thumb, str) and thumb.lower().startswith(("http://", "https://")):
        thumbnail = thumb
    else:
        thumbs = info.get("thumbnails")
        if isinstance(thumbs, list):
            for entry in thumbs:
                if isinstance(entry, dict):
                    candidate = entry.get("url")
                    if isinstance(candidate, str) and candidate.lower().startswith(
                        ("http://", "https://")
                    ):
                        thumbnail = candidate

    formats_video, formats_audio = build_formats(info, duration)
    if not formats_video and not formats_audio:
        raise AnalysisError("no_formats", friendly_message("no_formats"))

    if not platform_key:
        platform = detect_platform(webpage_url) or detect_platform(url)
        platform_key = platform.key if platform else "unknown"

    return MediaInfo(
        platform_key=platform_key,
        title=title,
        webpage_url=webpage_url,
        uploader=uploader,
        duration=duration,
        extractor=str(info.get("extractor_key") or info.get("extractor") or ""),
        thumbnail=thumbnail,
        formats_video=formats_video,
        formats_audio=formats_audio,
        playlist_item=playlist_item,
    )
