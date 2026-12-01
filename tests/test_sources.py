"""Checks on documentary segment sources (app/core/sources.py) and the Blender template catalogue.

    .venv-app\Scripts\python -m unittest discover -s tests -p "test_*.py"
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app.core import scriptmodel as sm  # noqa: E402
from app.core import sources  # noqa: E402
from test_pipeline import doc_script  # noqa: E402


class Sources(unittest.TestCase):
    def test_documentary_script_is_clean(self):
        self.assertEqual([p.message for p in sm.validate(doc_script()) if p.level == "error"], [])

    def test_template_catalogue(self):
        t = sources.templates()
        self.assertIn("artifact_turntable", t)
        for name, meta in t.items():
            self.assertEqual(meta["name"], name)
            self.assertTrue((sources.TEMPLATES / name / "build.py").is_file(), name)

    def test_template_events(self):
        """A template's own events (cut_and_paste's "move", clay_tablet's "write") pass; others do not."""
        s = doc_script()
        seg = s["segments"][1]
        seg["scene"] = {"template": "cut_and_paste", "params": {"area": 60, "diff": 7},
                        "shots": [{"camera": "orbit", "target": "board", "at": 0}],
                        "events": [{"do": d, "at": 1} for d in ("build", "cut", "halve", "move", "corner", "complete", "answer")]
                        + [{"do": "note", "text": "YBC 6967", "at": 0, "until": 2}]}
        self.assertEqual([p.message for p in sm.validate(s) if p.level == "error"], [])
        seg["scene"] = {"template": "clay_tablet", "shots": [{"camera": "push_in", "target": "page", "at": 0}],
                        "events": [{"do": "write", "number": [1, 12, 15], "line": 4, "caption": "72¼", "at": 2},
                                   {"do": "move", "at": 1}]}
        errors = [p.message for p in sm.validate(s) if p.level == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn('"do" must be one of', errors[0])

    def test_catches_mistakes(self):
        s = doc_script()
        sc = s["segments"][1]["scene"]
        sc["params"]["wobble"] = 1
        sc["params"]["light"] = "disco"
        sc["shots"].append({"camera": "spin", "target": "moon", "at": 9})
        sc["events"].append({"do": "explode", "target": "artifact", "at": 0})
        s["segments"][2]["source"] = "image"
        s["segments"][3]["source"] = "hologram"
        msgs = " | ".join(p.message for p in sm.validate(s))
        for want in ('no parameter "wobble"', '"light" must be one of', "camera must be one of", 'no target "moon"',
                     "past the last sentence", '"do" must be one of', 'needs "image"', '"source" must be one of'):
            self.assertIn(want, msgs)

    def test_unknown_template(self):
        s = doc_script()
        s["segments"][1]["scene"]["template"] = "atlantis"
        self.assertTrue(any('no Blender template "atlantis"' in p.message for p in sm.validate(s)))



if __name__ == "__main__":
    unittest.main()
