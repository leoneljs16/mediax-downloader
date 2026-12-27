import unittest

from core.url_detector import (
    clean_url,
    detect,
    detect_platform,
    get_platform,
    platform_by_key,
    supported_platforms,
)


class UrlDetectorTests(unittest.TestCase):
    def test_clean_url_accepts_https_and_strips_fragment_and_punctuation(self):
        url, code, message = clean_url(
            "  (https://www.youtube.com/watch?v=abc123#t=10),  "
        )
        self.assertEqual(code, "ok")
        self.assertEqual(message, "")
        self.assertEqual(url, "https://www.youtube.com/watch?v=abc123")

    def test_clean_url_adds_https_to_domain_only(self):
        url, code, _ = clean_url("youtu.be/dQw4w9WgXcQ")
        self.assertEqual(code, "ok")
        self.assertEqual(url, "https://youtu.be/dQw4w9WgXcQ")

    def test_clean_url_empty(self):
        self.assertEqual(clean_url("   ")[:2], (None, "empty"))
        self.assertEqual(clean_url(None)[:2], (None, "empty"))

    def test_clean_url_rejects_non_http_schemes(self):
        for raw in ("ftp://example.com/file", "javascript:alert(1)", "file:///etc/passwd"):
            url, code, _ = clean_url(raw)
            self.assertIsNone(url)
            self.assertIn(code, ("invalid_url", "invalid_scheme"))

    def test_clean_url_rejects_local_and_private_hosts(self):
        for raw in (
            "http://localhost:8000/video",
            "http://127.0.0.1/video",
            "http://192.168.1.10/video",
            "http://printer.local/video",
        ):
            url, code, _ = clean_url(raw)
            self.assertIsNone(url)
            self.assertIn(code, ("local_address", "invalid_url"))

    def test_clean_url_rejects_credentials(self):
        url, code, _ = clean_url("https://user:pass@youtube.com/watch?v=1")
        self.assertIsNone(url)
        self.assertEqual(code, "credentials")

    def test_clean_url_rejects_too_long_url(self):
        url, code, _ = clean_url("https://youtube.com/watch?v=" + "a" * 2100)
        self.assertIsNone(url)
        self.assertEqual(code, "too_long")

    def test_clean_url_rejects_invalid_text(self):
        url, code, _ = clean_url("bonjour tout le monde")
        self.assertIsNone(url)
        self.assertEqual(code, "invalid_url")

    def test_detects_known_platforms_and_subdomains(self):
        cases = {
            "https://www.youtube.com/watch?v=abc": "youtube",
            "https://m.youtube.com/watch?v=abc": "youtube",
            "https://youtu.be/abc": "youtube",
            "https://www.facebook.com/watch?v=1": "facebook",
            "https://fb.watch/abc": "facebook",
            "https://www.tiktok.com/@user/video/1": "tiktok",
            "https://www.instagram.com/reel/abc": "instagram",
            "https://x.com/user/status/1": "x",
            "https://twitter.com/user/status/1": "x",
            "https://www.pinterest.fr/pin/1": "pinterest",
            "https://www.reddit.com/r/python/comments/1": "reddit",
            "https://vimeo.com/12345": "vimeo",
            "https://t.me/channel/1": "telegram",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                platform = detect_platform(url)
                self.assertIsNotNone(platform)
                self.assertEqual(platform.key, expected)

    def test_unknown_domain_is_unsupported_by_detect(self):
        result = detect("https://example.com/video/123")
        self.assertFalse(result.valid)
        self.assertEqual(result.code, "unsupported")

    def test_detect_valid_youtube(self):
        result = detect("Regarde https://youtu.be/abc123 merci")
        self.assertTrue(result.valid)
        self.assertEqual(result.platform.key, "youtube")
        self.assertEqual(result.url, "https://youtu.be/abc123")

    def test_platform_lookup_fallback(self):
        self.assertIsNone(platform_by_key("inconnue"))
        fallback = get_platform("inconnue")
        self.assertEqual(fallback.name, "inconnue")
        self.assertTrue(supported_platforms())


if __name__ == "__main__":
    unittest.main()
