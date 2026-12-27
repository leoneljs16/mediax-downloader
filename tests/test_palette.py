import unittest

from ui.palette import PALETTE_KEYS, Palette, rgba


class PaletteTests(unittest.TestCase):
    def test_dark_and_light_modes(self):
        palette = Palette("dark")
        self.assertEqual(palette.mode, "dark")
        dark_bg = palette["bg"]
        self.assertEqual(palette.toggle(), "light")
        self.assertEqual(palette.mode, "light")
        self.assertNotEqual(palette["bg"], dark_bg)
        self.assertEqual(palette["button_text"], [1.0, 1.0, 1.0, 1.0])
        palette.set_mode("dark")
        self.assertEqual(palette["bg"], dark_bg)

    def test_unknown_mode_defaults_to_dark(self):
        palette = Palette("inconnu")
        self.assertEqual(palette.mode, "dark")

    def test_keys_and_getitem(self):
        palette = Palette()
        for key in PALETTE_KEYS:
            self.assertEqual(len(palette[key]), 4)
        self.assertEqual(palette.get("inconnue", "x"), "x")
        self.assertIsNone(palette.get("inconnue"))
        with self.assertRaises(KeyError):
            palette["inconnue"]
        self.assertFalse(hasattr(palette, "on_primary"))
        self.assertIn("button_text", PALETTE_KEYS)

    def test_rgba(self):
        color = rgba("#7C5CFF", 0.5)
        self.assertAlmostEqual(color[0], 124 / 255)
        self.assertAlmostEqual(color[1], 92 / 255)
        self.assertAlmostEqual(color[2], 1.0)
        self.assertEqual(color[3], 0.5)


if __name__ == "__main__":
    unittest.main()
