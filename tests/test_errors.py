import socket
import unittest

from core.errors import AnalysisError, classify_exception, friendly_message


class ErrorsTests(unittest.TestCase):
    def test_analysis_error_is_preserved(self):
        err = AnalysisError("drm", "Message personnalisé")
        self.assertEqual(classify_exception(err), ("drm", "Message personnalisé"))

    def test_network_exceptions(self):
        for exc in (TimeoutError("x"), socket.timeout("x"), ConnectionError("x")):
            code, message = classify_exception(exc)
            self.assertEqual(code, "network")
            self.assertTrue(message)

    def test_rule_classification(self):
        cases = {
            "ERROR: This video is protected by DRM": "drm",
            "Sign in to confirm you're not a bot": "bot",
            "This video is age-restricted": "age",
            "The uploader has not made this video available in your country": "region",
            "Unsupported URL: https://example.com": "unsupported",
            "Requested format is not available": "no_formats",
            "This live event will begin in 5 hours": "live",
            "Private video. Sign in if you've been granted access": "restricted",
            "Video unavailable": "unavailable",
            "HTTP Error 429: Too Many Requests": "blocked",
            "Unable to download webpage: timed out": "network",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify_exception(Exception(text))[0], expected)

    def test_unknown_and_oserror(self):
        self.assertEqual(classify_exception(ValueError("bizarre"))[0], "unknown")
        self.assertEqual(classify_exception(OSError("io"))[0], "network")

    def test_friendly_messages(self):
        self.assertIn("DRM", friendly_message("drm"))
        self.assertIn("connexion", friendly_message("network"))
        self.assertTrue(friendly_message("code inexistant"))


if __name__ == "__main__":
    unittest.main()
