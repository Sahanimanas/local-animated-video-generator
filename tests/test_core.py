"""Unit tests for the parts that need no engine: script validation, the piece catalogue, narration
bookkeeping, progress parsing and failure messages, and project files.

    .venv-app\\Scripts\\python -m unittest discover -s tests -p "test_*.py"
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import narration, pieces  # noqa: E402
from app.core import scriptmodel as sm  # noqa: E402
from app.core.progress import Progress, Readable, explain  # noqa: E402
from app.core.project import Project  # noqa: E402

ENGINE = (ROOT / "engine" / "explainer.py").read_text(encoding="utf-8") + (ROOT / "engine" / "characters.py").read_text(encoding="utf-8")


class Pieces(unittest.TestCase):
    def test_every_engine_piece_is_in_the_catalogue(self):
        # the kinds Explainer.build dispatches on
        kinds = set(pieces.ENGINE_KINDS)
        self.assertGreater(len(kinds), 20, "found too few piece kinds in explainer.py")
        self.assertIn("graph", kinds)
        self.assertEqual(kinds, set(pieces.BY_KIND), "the Insert piece menu and the engine disagree")

    def test_every_snippet_is_valid(self):
        for p in pieces.PIECES:
            probs = sm.validate_piece(p.snippet, 4)
            self.assertEqual([x.message for x in probs], [], p.kind)

    def test_every_group_has_pieces(self):
        for g in pieces.GROUPS:
            self.assertTrue(any(p.group == g for p in pieces.PIECES), g)


class Validation(unittest.TestCase):
    def test_template_is_clean(self):
        self.assertEqual(sm.validate(sm.template()), [])

    def test_engine_example_is_clean(self):
        ex = Path(r"C:\Users\HP\Desktop\brainwave\skolar-platform\design\ai-tutor\video\scripts\maths-4-scope.en.json")
        if not ex.exists():
            self.skipTest("the engine's example script is not on this PC")
        self.assertEqual([p.message for p in sm.validate(json.loads(ex.read_text(encoding="utf-8")))], [])

    def test_catches_mistakes(self):
        s = sm.template()
        s["segments"][1]["id"] = s["segments"][0]["id"]
        s["segments"][2]["visual"].append({"t": "nope"})
        s["segments"][2]["visual"].append({"t": "math", "at": 9})
        s["segments"][3]["say"] = []
        s["segments"][0]["visual"][1]["at"] = "one"
        msgs = [(p.level, p.segment, p.message) for p in sm.validate(s)]
        text = " | ".join(m for _, _, m in msgs)
        self.assertIn("is used by segment 1", text)
        self.assertIn('unknown piece type "nope"', text)
        self.assertIn('"math" needs "text"', text)
        self.assertIn("past the last sentence", text)
        self.assertIn("at least one sentence", text)
        self.assertIn("must be a sentence number", text)

    def test_steps_at_list_too_short(self):
        probs = sm.validate_piece({"t": "steps", "items": ["a", "b", "c"], "at": [0, 1]}, 3)
        self.assertTrue(any(p.level == "error" for p in probs))

    def test_devanagari_wants_nirmala(self):
        s = sm.template()
        s["segments"][0]["show"] = "द्विघात समीकरण"
        self.assertTrue(any("Nirmala UI" in p.message for p in sm.validate(s)))
        s["font"] = "Nirmala UI"
        self.assertFalse(any("Nirmala UI" in p.message for p in sm.validate(s)))

    def test_bad_json_names_the_line(self):
        with self.assertRaises(ValueError) as cm:
            sm.loads('{\n "a": 1,\n}')
        self.assertIn("line 3", str(cm.exception))


class Narration(unittest.TestCase):
    def test_status_follows_words_and_voice(self):
        with tempfile.TemporaryDirectory() as d:
            audio = Path(d)
            s = sm.template()
            ids = [g["id"] for g in s["segments"]]
            self.assertEqual(set(narration.status(s, audio).values()), {"missing"})
            for i in ids:
                (audio / f"{i}.wav").write_bytes(b"RIFF")
            (audio / "cues.json").write_text(json.dumps({i: [0.0] for i in ids}), encoding="utf-8")
            narration.plan(s, audio)
            self.assertEqual(set(narration.status(s, audio).values()), {"ok"})
            s["segments"][1]["say"][0] = "Different words."
            st = narration.status(s, audio)
            self.assertEqual(st[ids[1]], "stale")
            self.assertEqual(narration.drop_stale(s, audio), [ids[1]])
            self.assertFalse((audio / f"{ids[1]}.wav").exists())
            self.assertNotIn(ids[1], json.loads((audio / "cues.json").read_text(encoding="utf-8")))
            s["voice"] = "bf_emma"
            self.assertNotIn("ok", set(narration.status(s, audio).values()))


class Progressing(unittest.TestCase):
    def test_narration(self):
        p = Progress("narrate")
        for ln in ["LAVG-TOTAL 4 3", "  s01_intro: kept (8.2s)", "  s02_rule: 11.6s"]:
            p.feed(ln)
        self.assertAlmostEqual(p.fraction, 0.49, places=2)
        p.feed("Done: 40.0s of narration in X")
        self.assertEqual(p.fraction, 1.0)

    def test_render_moves_with_segments_and_animations(self):
        p = Progress("render", [10, 10, 10, 10])
        p.feed("LAVG-SEGMENT 1 4 s01")
        a = p.fraction
        p.feed("  INFO  Animation 0 : Partial movie file written in 'x.mp4'")
        p.feed("  INFO  Animation 1 : Partial movie file written in 'x.mp4'")
        b = p.fraction
        p.feed("LAVG-SEGMENT 3 4 s03")
        c = p.fraction
        self.assertTrue(a < b < c, (a, b, c))
        self.assertAlmostEqual(c, 0.48, places=2)
        p.feed("LAVG-RENDERED")
        self.assertGreaterEqual(p.fraction, 0.97)


class ReadableLog(unittest.TestCase):
    def test_render_shows_segments_and_problems_only(self):
        t = [0.0]
        r = Readable("render", clock=lambda: t[0])
        shown = []
        for ln in ["> python -m manim render ...", "LAVG-SEGMENT 1 2 s01_intro",
                   "INFO  Animation 0 : Partial movie file written in 'x.mp4'",
                   "INFO  Animation 1 : Partial movie file written in 'x.mp4'",
                   "C:/torch/x.py:12: FutureWarning: deprecated", "  WeightNorm.apply(module)",
                   "WARNING  font fallback", "LAVG-SEGMENT 2 2 s02_rule", "LAVG-RENDERED", "INFO  Rendered AppExplainer"]:
            if ln.startswith("LAVG-SEGMENT 2"):
                t[0] = 75.0
            shown += r.feed(ln)
        self.assertEqual(shown, ["Segment 1 of 2: s01_intro", "WARNING  font fallback", "  done: 2 animations, 1:15",
                                 "Segment 2 of 2: s02_rule", "  done: 0 animations, 0:00", "Writing the video file"])

    def test_traceback_is_shown_whole(self):
        r = Readable("render")
        out = []
        for ln in ["INFO  Animation 0 : Partial movie file written", "Traceback (most recent call last):",
                   '  File "x.py", line 3', "KeyError: 'text'"]:
            out += r.feed(ln)
        self.assertEqual(out, ["Traceback (most recent call last):", '  File "x.py", line 3', "KeyError: 'text'"])

    def test_narration(self):
        r = Readable("narrate")
        out = []
        for ln in ["LAVG-TOTAL 4 3", "Loading Kokoro...", "  s01_intro: kept (8.2s)", "  s02_rule: 11.6s", "LAVG-NARRATED"]:
            out += r.feed(ln)
        self.assertEqual(out, ["Narrating 3 of 4 segments", "Loading Kokoro...", "s01_intro: kept, 8.2 s of speech",
                               "s02_rule: 11.6 s of speech"])


class Failures(unittest.TestCase):
    def test_messages(self):
        self.assertIn("no manim", explain("render", "ModuleNotFoundError: No module named 'manim'", 1).title)
        self.assertIn("no piece called", explain("render", "ValueError: unknown visual wobble", 1).title)
        self.assertIn("missing \"text\"", explain("render", "KeyError: 'text'", 1).title)
        self.assertIn("in use", explain("render", "PermissionError: [WinError 32] The process cannot access", 1).title)
        self.assertIn("not valid JSON", explain("narrate", "json.decoder.JSONDecodeError: Expecting value", 1).title)
        f = explain("render", "Traceback...\nZeroDivisionError: division by zero", 1)
        self.assertIn("ZeroDivisionError", f.hint)


class Projects(unittest.TestCase):
    def test_create_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Project.create(Path(d) / "demo", "Demo")
            self.assertTrue(p.script_path.exists() and p.audio_dir.exists() and p.output_dir.exists())
            s = p.load()
            s["header"] = "Changed · ünïcode"
            p.save(s)
            self.assertEqual(p.load()["header"], "Changed · ünïcode")
            self.assertEqual(p.output_file("480p").name, "demo_480p.mp4")
            with self.assertRaises(FileExistsError):
                Project.create(Path(d) / "demo", "Again")


if __name__ == "__main__":
    unittest.main()
