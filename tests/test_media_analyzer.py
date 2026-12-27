import unittest

from core.errors import AnalysisError
from core.media_analyzer import (
    analyze_url,
    build_formats,
    clean_title,
    ytdlp_available,
)
from core.models import MediaFormat, MediaInfo


class FakeYDL:
    def __init__(self, info=None, error=None, options=None):
        self.info = info
        self.error = error
        self.options = options or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=False):
        if self.error is not None:
            raise self.error
        return self.info


class BuildFormatsTests(unittest.TestCase):
    def test_muxed_video_and_audio_only_are_selected(self):
        info = {
            "formats": [
                {
                    "format_id": "137",
                    "ext": "mp4",
                    "height": 1080,
                    "fps": 30,
                    "filesize": 80_000_000,
                    "vcodec": "avc1.640028",
                    "acodec": "mp4a.40.2",
                    "protocol": "https",
                    "url": "https://cdn/video",
                },
                {
                    "format_id": "22",
                    "ext": "mp4",
                    "height": 720,
                    "fps": 60,
                    "filesize": 40_000_000,
                    "vcodec": "avc1.64001F",
                    "acodec": "mp4a.40.2",
                    "protocol": "https",
                    "url": "https://cdn/video",
                },
                {
                    "format_id": "140",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 128,
                    "filesize": 4_000_000,
                    "protocol": "https",
                    "url": "https://cdn/audio",
                },
                {
                    "format_id": "251",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                    "protocol": "https",
                    "url": "https://cdn/audio",
                },
            ]
        }
        videos, audios = build_formats(info, duration=245)
        self.assertEqual([v.format_id for v in videos], ["137", "22"])
        # webm audio seul n'est pas proposé (extension audio non prise en charge).
        self.assertEqual([a.format_id for a in audios], ["140"])
        self.assertEqual(videos[0].kind, "video")
        self.assertEqual(videos[1].label, "720p60 • MP4")
        self.assertIn("H.264/AAC", videos[0].detail)
        self.assertEqual(audios[0].label, "Audio M4A")
        self.assertEqual(audios[0].kind, "audio")

    def test_separate_streams_hls_and_pseudo_formats_are_ignored(self):
        info = {
            "formats": [
                {
                    "format_id": "137",
                    "ext": "mp4",
                    "height": 1080,
                    "vcodec": "avc1",
                    "acodec": "none",  # vidéo seule : nécessiterait ffmpeg
                    "url": "https://cdn/video",
                },
                {
                    "format_id": "140-dash",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a",
                    "protocol": "m3u8_native",
                    "url": "https://cdn/audio",
                },
                {
                    "format_id": "22+140",
                    "ext": "mp4",
                    "height": 720,
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "protocol": "https",
                    "url": "https://cdn/video",
                },
                {
                    "format_id": "bestvideo",
                    "ext": "mp4",
                    "height": 720,
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "protocol": "https",
                    "url": "https://cdn/video",
                },
            ]
        }
        videos, audios = build_formats(info)
        self.assertEqual(videos, [])
        self.assertEqual(audios, [])

    def test_direct_single_format_info(self):
        info = {
            "url": "https://cdn/file.mp4",
            "ext": "mp4",
            "height": 480,
            "vcodec": "avc1",
            "acodec": "mp4a",
            "title": "Direct",
        }
        videos, audios = build_formats(info)
        # Un format sans identifiant exploitable est ignoré (pas de faux format).
        self.assertEqual(videos, [])
        self.assertEqual(audios, [])

    def test_duplicate_height_prefers_mp4_and_better_tbr(self):
        def fmt(format_id, ext, height, tbr, fps=30):
            return {
                "format_id": format_id,
                "ext": ext,
                "height": height,
                "tbr": tbr,
                "fps": fps,
                "vcodec": "avc1",
                "acodec": "mp4a",
                "url": "https://cdn/v",
            }

        info = {
            "formats": [
                fmt("1", "webm", 720, 900),
                fmt("2", "mp4", 720, 1200),
                fmt("3", "mp4", 720, 1500),
            ]
        }
        videos, _ = build_formats(info)
        # webm et mp4 restent deux formats distincts ; le mp4 est trié avant.
        self.assertEqual([v.format_id for v in videos], ["3", "1"])

    def test_size_estimate_and_missing_values(self):
        fmt = MediaFormat("1", "video", "720p", "mp4", tbr=1000, duration_hint=60)
        self.assertEqual(fmt.size_estimate, int(1000 * 1000 / 8 * 60))
        self.assertTrue(fmt.size_text.startswith("≈ "))
        unknown = MediaFormat("2", "video", "Vidéo", "mp4")
        self.assertEqual(unknown.size_text, "Taille inconnue")


class AnalyzeUrlTests(unittest.TestCase):
    def make_info(self, **overrides):
        info = {
            "title": "  Vidéo   de\n test  ",
            "uploader": "Chaîne test",
            "duration": 100,
            "webpage_url": "https://www.youtube.com/watch?v=abc",
            "thumbnail": "https://img/thumb.jpg",
            "formats": [
                {
                    "format_id": "22",
                    "ext": "mp4",
                    "height": 720,
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "url": "https://cdn/video",
                }
            ],
        }
        info.update(overrides)
        return info

    def test_analyze_success_and_options_are_safe(self):
        captured = {}

        def factory(options):
            captured.update(options)
            return FakeYDL(self.make_info(), options=options)

        result = analyze_url(
            "https://www.youtube.com/watch?v=abc", ydl_factory=factory
        )
        self.assertIsInstance(result, MediaInfo)
        self.assertEqual(result.title, "Vidéo de test")
        self.assertEqual(result.platform_key, "youtube")
        self.assertEqual(result.uploader, "Chaîne test")
        self.assertEqual(result.duration, 100)
        self.assertEqual(len(result.formats_video), 1)
        self.assertFalse(result.playlist_item)
        self.assertEqual(captured["playlist_items"], "1")
        self.assertTrue(captured["skip_download"])
        self.assertTrue(captured["noplaylist"])
        self.assertIs(captured["geo_bypass"], False)
        self.assertIs(captured["nocheckcertificate"], False)
        self.assertNotIn("cookiefile", captured)
        self.assertNotIn("cookiesfrombrowser", captured)

    def test_playlist_uses_first_entry(self):
        info = self.make_info(
            _type="playlist",
            entries=[
                {"title": "Premier", "formats": [
                    {"format_id": "22", "ext": "mp4", "height": 720,
                     "vcodec": "avc1", "acodec": "mp4a", "url": "https://cdn/v"}
                ]},
                {"title": "Deuxième"},
            ],
        )
        result = analyze_url(
            "https://www.youtube.com/playlist?list=abc",
            ydl_factory=lambda options: FakeYDL(info, options=options),
        )
        self.assertTrue(result.playlist_item)
        self.assertEqual(result.title, "Premier")

    def test_live_and_empty_playlist_raises(self):
        live = self.make_info(is_live=True)
        with self.assertRaises(AnalysisError) as ctx:
            analyze_url(
                "https://www.youtube.com/watch?v=abc",
                ydl_factory=lambda options: FakeYDL(live, options=options),
            )
        self.assertEqual(ctx.exception.code, "live")

        empty = self.make_info(_type="playlist", entries=[])
        with self.assertRaises(AnalysisError) as ctx:
            analyze_url(
                "https://www.youtube.com/playlist?list=abc",
                ydl_factory=lambda options: FakeYDL(empty, options=options),
            )
        self.assertEqual(ctx.exception.code, "unavailable")

    def test_no_formats_raises(self):
        info = self.make_info(formats=[{"format_id": "1", "ext": "mp4",
                                        "acodec": "none", "vcodec": "avc1",
                                        "url": "https://cdn/v"}])
        with self.assertRaises(AnalysisError) as ctx:
            analyze_url(
                "https://www.youtube.com/watch?v=abc",
                ydl_factory=lambda options: FakeYDL(info, options=options),
            )
        self.assertEqual(ctx.exception.code, "no_formats")

    def test_exception_is_classified(self):
        with self.assertRaises(AnalysisError) as ctx:
            analyze_url(
                "https://www.youtube.com/watch?v=abc",
                ydl_factory=lambda options: FakeYDL(
                    error=Exception("This video is protected by DRM"), options=options
                ),
            )
        self.assertEqual(ctx.exception.code, "drm")
        self.assertIn("DRM", ctx.exception.message)

    def test_clean_title_and_dependency_flag(self):
        self.assertEqual(clean_title(""), "Contenu sans titre")
        self.assertEqual(clean_title("a\x00b\n c"), "a b c")
        self.assertEqual(len(clean_title("x" * 300)), 200)
        self.assertIsInstance(ytdlp_available(), bool)


if __name__ == "__main__":
    unittest.main()
