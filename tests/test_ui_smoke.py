import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class UiSmokeTests(unittest.TestCase):
    def test_headless_ui_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "result.json")
            env = os.environ.copy()
            env.update(
                {
                    "SDL_VIDEODRIVER": "offscreen",
                    "KIVY_NO_ARGS": "1",
                    "MEDIAX_NO_RESIZE": "1",
                    "MEDIAX_SMOKE_OUT": output,
                    "TMPDIR": tmp,
                }
            )
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tests" / "ui_smoke_scenario.py")],
                cwd=str(ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=110,
            )
            self.assertTrue(
                os.path.isfile(output),
                f"scénario UI sans résultat (code {proc.returncode}):\n{proc.stdout}",
            )
            with open(output, encoding="utf-8") as handle:
                result = json.load(handle)
            self.assertEqual(
                result.get("status"),
                "ok",
                f"{result.get('error')}\nSortie:\n{proc.stdout}",
            )
            self.assertEqual(result.get("download_status"), "completed")
            self.assertEqual(result.get("download_size"), 100)
            self.assertEqual(result.get("actions"), 3)
            self.assertEqual(result.get("theme"), "dark")
            self.assertEqual(result.get("error_code"), "drm")
            self.assertTrue(result.get("storage_dir"))


if __name__ == "__main__":
    unittest.main()
