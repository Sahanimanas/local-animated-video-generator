"""Unit tests for the doctor's documentary checks that need no Blender, FFmpeg or GPU: parsing and verdicts.

    .venv-app\Scripts\python -m unittest discover -s tests -p "test_*.py"
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runner"))

import doctor_check as D  # noqa: E402

BLENDER = r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"


class BlenderVersion(unittest.TestCase):
    def test_lts_line(self):
        self.assertEqual(D.blender_version("Blender 4.5.10 LTS"), (4, 5))

    def test_other_versions_and_noise(self):
        self.assertEqual(D.blender_version("Blender 5.0.1"), (5, 0))
        self.assertIsNone(D.blender_version(""))
        self.assertIsNone(D.blender_version("Read prefs: ..."))


class GpuPreference(unittest.TestCase):
    def test_high_performance(self):
        prefs = {"DirectXUserGlobalSettings": "VRROptimizeEnable=0;", BLENDER: "GpuPreference=2;"}
        self.assertEqual(D.gpu_preference(BLENDER, prefs), 2)

    def test_path_case_and_slashes_do_not_matter(self):
        prefs = {BLENDER.lower().replace("\\", "/"): "SwapEffectUpgradeEnable=1;GpuPreference=1;"}
        self.assertEqual(D.gpu_preference(BLENDER, prefs), 1)

    def test_unset(self):
        self.assertIsNone(D.gpu_preference(BLENDER, {}))
        self.assertIsNone(D.gpu_preference(BLENDER, {BLENDER: "SwapEffectUpgradeEnable=1;"}))


class FreeDisk(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(D.disk_check(194e9, "C:\\")["status"], "ok")
        self.assertEqual(D.disk_check(12e9, "C:\\")["status"], "warn")
        self.assertEqual(D.disk_check(2e9, "C:\\")["status"], "fail")


if __name__ == "__main__":
    unittest.main()
