"""Modèles de données partagés entre le cœur, la base et l'interface."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from .utils import format_bytes


def _codec_video_label(codec: Optional[str]) -> str:
    codec = (codec or "").lower()
    if not codec or codec == "none":
        return ""
    if codec.startswith(("avc", "h264", "h.264")):
        return "H.264"
    if codec.startswith(("hev", "hvc", "h265", "h.265")):
        return "H.265"
    if codec.startswith(("vp9", "vp09")):
        return "VP9"
    if codec.startswith(("av01", "av1")):
        return "AV1"
    if codec.startswith(("vp8", "vp08")):
        return "VP8"
    return ""


def _codec_audio_label(codec: Optional[str]) -> str:
    codec = (codec or "").lower()
    if not codec or codec == "none":
        return ""
    if codec.startswith(("mp4a", "aac")):
        return "AAC"
    if codec.startswith("opus"):
        return "Opus"
    if codec.startswith("mp3"):
        return "MP3"
    if codec.startswith("vorbis"):
        return "Vorbis"
    if codec.startswith("flac"):
        return "FLAC"
    return ""


@dataclass
class MediaFormat:
    """Un format directement téléchargeable (déjà muxé ou audio seul)."""

    format_id: str
    kind: str  # "video" ou "audio"
    label: str
    ext: str
    height: Optional[int] = None
    width: Optional[int] = None
    fps: Optional[float] = None
    filesize: Optional[int] = None
    filesize_approx: Optional[int] = None
    tbr: Optional[float] = None
    abr: Optional[float] = None
    vcodec: str = ""
    acodec: str = ""

    @property
    def size_estimate(self) -> Optional[int]:
        if self.filesize:
            return int(self.filesize)
        if self.filesize_approx:
            return int(self.filesize_approx)
        if self.tbr and self.duration_hint:
            return int(self.tbr * 1000 / 8 * self.duration_hint)
        return None

    # Utilisé uniquement pour estimer si la taille est absente.
    duration_hint: Optional[float] = field(default=None, repr=False, compare=False)

    @property
    def size_text(self) -> str:
        size = self.size_estimate
        if not size:
            return "Taille inconnue"
        prefix = "≈ " if self.filesize is None else ""
        return prefix + format_bytes(size)

    @property
    def detail(self) -> str:
        parts = []
        if self.kind == "video":
            if self.size_estimate:
                parts.append(self.size_text)
            if self.fps:
                parts.append(f"{int(round(self.fps))} i/s")
            parts.append(self.ext.upper())
            video_codec = _codec_video_label(self.vcodec)
            audio_codec = _codec_audio_label(self.acodec)
            codecs = "/".join(c for c in (video_codec, audio_codec) if c)
            if codecs:
                parts.append(codecs)
        else:
            if self.size_estimate:
                parts.append(self.size_text)
            bitrate = self.abr or self.tbr
            if bitrate:
                parts.append(f"{int(round(bitrate))} kbps")
            parts.append(self.ext.upper())
            audio_codec = _codec_audio_label(self.acodec)
            if audio_codec:
                parts.append(audio_codec)
        return " • ".join(parts)


@dataclass
class MediaInfo:
    platform_key: str
    title: str
    webpage_url: str
    uploader: str = ""
    duration: Optional[int] = None
    extractor: str = ""
    thumbnail: str = ""
    formats_video: list[MediaFormat] = field(default_factory=list)
    formats_audio: list[MediaFormat] = field(default_factory=list)
    playlist_item: bool = False

    @property
    def recommended_video(self) -> Optional[MediaFormat]:
        return self.formats_video[0] if self.formats_video else None

    @property
    def recommended_audio(self) -> Optional[MediaFormat]:
        return self.formats_audio[0] if self.formats_audio else None

    def formats_for(self, kind: str) -> list[MediaFormat]:
        return self.formats_video if kind == "video" else self.formats_audio

    def find_format(self, kind: str, format_id: str) -> Optional[MediaFormat]:
        for fmt in self.formats_for(kind):
            if fmt.format_id == format_id:
                return fmt
        return None


@dataclass
class DownloadTask:
    id: str
    url: str
    platform: str
    title: str
    format_id: str
    format_label: str
    kind: str
    ext: str
    status: str = "queued"
    progress: float = 0.0
    downloaded_bytes: int = 0
    total_bytes: int = 0
    speed: float = 0.0
    eta: Optional[int] = None
    filepath: str = ""
    error: str = ""
    duration: Optional[int] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    @property
    def is_active(self) -> bool:
        return self.status in ("queued", "downloading", "finalizing")


@dataclass
class LibraryItem:
    title: str
    platform: str
    filepath: str
    kind: str = "video"
    ext: str = ""
    size: int = 0
    duration: Optional[int] = None
    format_label: str = ""
    download_id: str = ""
    created_at: float = field(default_factory=time.time)
    id: Optional[int] = None
