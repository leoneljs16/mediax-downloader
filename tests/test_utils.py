import unittest
from datetime import datetime

from core import utils


class UtilsTests(unittest.TestCase):
    def test_format_bytes(self):
        self.assertEqual(utils.format_bytes(None), "Taille inconnue")
        self.assertEqual(utils.format_bytes(0), "0 o")
        self.assertEqual(utils.format_bytes(1023), "1023 o")
        self.assertEqual(utils.format_bytes(1024), "1 Ko")
        self.assertEqual(utils.format_bytes(1536), "1,5 Ko")
        self.assertEqual(utils.format_bytes(5 * 1024 * 1024), "5 Mo")
        self.assertEqual(utils.format_bytes(120 * 1024 * 1024), "120 Mo")
        self.assertEqual(utils.format_bytes(-5), "0 o")

    def test_format_speed(self):
        self.assertEqual(utils.format_speed(0), "")
        self.assertEqual(utils.format_speed(None), "")
        self.assertEqual(utils.format_speed(1.4 * 1024 * 1024), "1,4 Mo/s")

    def test_format_duration(self):
        self.assertEqual(utils.format_duration(None), "")
        self.assertEqual(utils.format_duration(0), "0:00")
        self.assertEqual(utils.format_duration(65), "1:05")
        self.assertEqual(utils.format_duration(3661), "1:01:01")

    def test_format_eta(self):
        self.assertEqual(utils.format_eta(None), "")
        self.assertEqual(utils.format_eta(41), "41 s")
        self.assertEqual(utils.format_eta(125), "2 min 05 s")
        self.assertEqual(utils.format_eta(3725), "1 h 02 min")

    def test_format_percent_clamped(self):
        self.assertEqual(utils.format_percent(None), "0 %")
        self.assertEqual(utils.format_percent(42.4), "42 %")
        self.assertEqual(utils.format_percent(150), "100 %")
        self.assertEqual(utils.format_percent(-5), "0 %")

    def test_date_bucket(self):
        now = datetime(2026, 12, 27, 12, 0).timestamp()
        self.assertEqual(utils.date_bucket(now, now=now), "Aujourd'hui")
        self.assertEqual(
            utils.date_bucket(datetime(2026, 12, 26, 12, 0).timestamp(), now=now),
            "Hier",
        )
        self.assertEqual(
            utils.date_bucket(datetime(2026, 12, 22, 12, 0).timestamp(), now=now),
            "7 derniers jours",
        )
        self.assertEqual(
            utils.date_bucket(datetime(2026, 10, 1, 12, 0).timestamp(), now=now),
            "01/10",
        )
        self.assertEqual(
            utils.date_bucket(datetime(2025, 10, 1, 12, 0).timestamp(), now=now),
            "01/10/2025",
        )

    def test_status_helpers(self):
        self.assertEqual(utils.status_label("downloading"), "Téléchargement")
        self.assertEqual(utils.status_label("inconnu"), "Inconnu")
        self.assertEqual(utils.status_short_label("completed"), "Terminé")
        self.assertEqual(utils.status_color_key("completed"), "success")
        self.assertEqual(utils.status_color_key("error"), "error")
        self.assertEqual(utils.status_color_key("inconnu"), "muted")

    def test_clamp_and_truncate(self):
        self.assertEqual(utils.clamp(5, 0, 10), 5)
        self.assertEqual(utils.clamp(-1, 0, 10), 0)
        self.assertEqual(utils.clamp(20, 0, 10), 10)
        self.assertEqual(utils.truncate("  a   b  c ", 20), "a b c")
        self.assertEqual(len(utils.truncate("x" * 50, 20)), 20)
        self.assertTrue(utils.truncate("x" * 50, 20).endswith("…"))


if __name__ == "__main__":
    unittest.main()
