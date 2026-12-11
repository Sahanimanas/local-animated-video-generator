"""Unit tests for the Video Studio modules (studio/). No network, Sarvam, Kokoro or speech engine needed.

    .venv-app\\Scripts\\python -m unittest tests.test_studio -v
"""
from __future__ import annotations

import array
import base64
import io
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import audio as au  # noqa: E402
from studio import eta, timeline  # noqa: E402
from studio import script as sp  # noqa: E402
from studio.render import RATIOS, size_for  # noqa: E402
from studio.render.palettes import PALETTES  # noqa: E402
from studio.tts import sarvam  # noqa: E402

try:
    import PySide6  # noqa: F401

    HAVE_QT = True
except ImportError:  # pragma: no cover
    HAVE_QT = False


def tone(seconds: float, freq: float = 440.0, amp: int = 10000, rate: int = au.RATE) -> array.array:
    n = int(round(seconds * rate))
    return array.array("h", (int(amp * math.sin(2 * math.pi * freq * i / rate)) for i in range(n)))


# ---------------------------------------------------------------------- script
class ScriptTests(unittest.TestCase):
    def test_title_headings_and_scenes(self):
        raw = ("# How solar panels work\n\n## Sunlight\nPhotons hit the panel. Electrons move!\n\n"
               "A second scene here?\nIt continues on this line.\n\n\n## Current\nThe end.")
        s = sp.parse(raw)
        self.assertEqual(s.title, "How solar panels work")
        self.assertEqual(len(s.scenes), 3)
        self.assertEqual(s.scenes[0].heading, "Sunlight")
        self.assertEqual(s.scenes[0].sentences, ["Photons hit the panel.", "Electrons move!"])
        self.assertEqual(s.scenes[1].heading, "")
        self.assertEqual(s.scenes[1].sentences, ["A second scene here?", "It continues on this line."])
        self.assertEqual(s.scenes[2].heading, "Current")
        self.assertEqual(s.words, sum(len(sc.text.split()) for sc in s.scenes))

    def test_hash_later_is_not_a_title(self):
        s = sp.parse("First scene.\n\n# Not a title")
        self.assertEqual(s.title, "")
        self.assertEqual(len(s.scenes), 2)

    def test_sentence_split_danda_and_marks(self):
        parts = sp.split_sentences("धूप आती है। फिर क्या होता है? बिजली बनती है! Done.")
        self.assertEqual(parts, ["धूप आती है।", "फिर क्या होता है?", "बिजली बनती है!", "Done."])
        self.assertEqual(sp.split_sentences("  "), [])
        self.assertEqual(sp.split_sentences('He said "stop." Then left.'), ['He said "stop."', "Then left."])

    def test_long_scene_is_split_under_limit(self):
        sentence = "This sentence is about forty five chars long. "
        raw = "## Big\n" + sentence * 150  # ~6,900 characters in one paragraph
        s = sp.parse(raw)
        self.assertGreater(len(s.scenes), 1)
        for sc in s.scenes:
            self.assertLessEqual(len(sc.text), sp.MAX_SCENE_CHARS)
        self.assertEqual(s.scenes[0].heading, "Big")
        self.assertTrue(all(sc.heading == "" for sc in s.scenes[1:]))

    def test_one_giant_sentence_is_cut(self):
        s = sp.parse("word " * 1200)  # one sentence, ~6,000 characters
        self.assertGreater(len(s.scenes), 1)
        for sc in s.scenes:
            self.assertLessEqual(len(sc.text), sp.MAX_SCENE_CHARS)

    def test_slug(self):
        self.assertEqual(sp.slug("How Solar Panels Work!"), "how-solar-panels-work")
        self.assertEqual(sp.slug("नमस्ते दुनिया"), "video")
        self.assertEqual(sp.slug(""), "video")
        self.assertLessEqual(len(sp.slug("a" * 100)), 40)


# ---------------------------------------------------------------------- audio
class AudioTests(unittest.TestCase):
    def test_write_read_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.wav"
            data = tone(0.25)
            au.write(p, data)
            back = au.read(p)
            self.assertEqual(list(back), list(data))
            self.assertAlmostEqual(au.duration(p), 0.25, places=3)

    def test_silence_length(self):
        self.assertEqual(len(au.silence(0.5)), au.RATE // 2)

    def test_pauses_and_snapping(self):
        signal = tone(1.0) + au.silence(0.5) + tone(1.0)
        levels = au.loudness(signal)
        self.assertEqual(len(levels), int(2.5 / au.HOP_S))
        gaps = au.pauses(levels)
        self.assertEqual(len(gaps), 1)
        start, end, length = gaps[0]
        self.assertAlmostEqual(start, 1.0, delta=0.03)
        self.assertAlmostEqual(end, 1.5, delta=0.03)
        self.assertAlmostEqual(length, 0.5, delta=0.05)
        starts = au.sentence_starts(["aaaa bbbb", "cccc dddd"], 2.5, gaps)
        self.assertEqual(starts[0], 0.0)
        self.assertAlmostEqual(starts[1], end - 0.04, delta=0.01)  # snapped to the end of the pause

    def test_sentence_starts_without_pauses(self):
        starts = au.sentence_starts(["a" * 10, "b" * 30, "c" * 10], 10.0, [])
        self.assertEqual(len(starts), 3)
        self.assertEqual(starts, sorted(starts))
        self.assertLess(starts[-1], 10.0)
        self.assertEqual(au.sentence_starts([], 3.0, []), [])

    def test_word_times(self):
        words = ["one", "three", "a", "seventeen"]
        times = au.word_times(words, 2.0, 5.0)
        self.assertEqual(len(times), 4)
        self.assertAlmostEqual(times[0][0], 2.0)
        prev = 2.0
        for a, b in times:
            self.assertGreaterEqual(a, prev - 1e-9)
            self.assertGreater(b, a)
            prev = b
        self.assertLessEqual(times[-1][1], 5.0)
        self.assertEqual(au.word_times([], 0, 1), [])


# ---------------------------------------------------------------------- timeline
def _scenes():
    return [{"text": "Hello there. Second line.", "heading": "Intro", "sentences": ["Hello there.", "Second line."]},
            {"text": "नमस्ते दोस्तों।", "heading": "", "sentences": ["नमस्ते दोस्तों।"]}]


class TimelineTests(unittest.TestCase):
    def test_build_with_title(self):
        plan = timeline.build(_scenes(), [1.0, 0.5], [[], []], "A title")
        self.assertEqual(plan["title_end"], timeline.TITLE_S)
        s0, s1 = plan["scenes"]
        self.assertAlmostEqual(s0["start"], timeline.TITLE_S)
        self.assertAlmostEqual(s1["start"], timeline.TITLE_S + 1.0 + timeline.SCENE_GAP_S)
        self.assertEqual(s0["heading"], "Intro")
        self.assertEqual(len(s0["sentences"]), 2)
        self.assertEqual(s0["sentences"][1]["words"][-1]["text"], "line.")
        for sc in plan["scenes"]:
            for se in sc["sentences"]:
                self.assertGreaterEqual(se["start"], sc["start"] - 1e-6)
                self.assertLessEqual(se["end"], sc["end"] + 1e-6)
        self.assertAlmostEqual(plan["duration"],
                               timeline.TITLE_S + 1.0 + timeline.SCENE_GAP_S + 0.5 + timeline.TAIL_S, places=3)

    def test_build_without_title(self):
        plan = timeline.build(_scenes(), [1.0, 0.5], [[], []], "")
        self.assertEqual(plan["title_end"], 0.0)
        self.assertAlmostEqual(plan["scenes"][0]["start"], timeline.LEAD_S)

    def test_duration_matches_assembled_track(self):
        for title in ("", "T"):
            with tempfile.TemporaryDirectory() as d:
                wavs = []
                for i, secs in enumerate((1.0, 0.5)):
                    p = Path(d) / f"s{i}.wav"
                    au.write(p, tone(secs))
                    wavs.append(p)
                track = Path(d) / "narration.wav"
                seconds = timeline.assemble(wavs, bool(title), track)
                plan = timeline.build(_scenes(), [1.0, 0.5], [[], []], title)
                self.assertAlmostEqual(seconds, au.duration(track), places=4)
                self.assertLess(abs(plan["duration"] - seconds), 0.001)


# ---------------------------------------------------------------------- eta
class EtaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rates = eta.Rates(Path(self.tmp.name) / "stats.json")

    def tearDown(self):
        self.tmp.cleanup()

    def _plan(self, **kw):
        args = dict(engine="sarvam", chars=1200, scenes=4, cached_chars=0, cached_scenes=0, pace=1.0, title=True,
                    style="kinetic", width=1080, height=1920, fps=30)
        args.update(kw)
        return self.rates.plan(**args)

    def test_plan_total_is_sum_of_stages(self):
        p = self._plan()
        self.assertAlmostEqual(p["total"], sum(p["stages"].values()))
        self.assertEqual(set(p["stages"]), set(eta.STAGES))
        self.assertGreater(p["audio_seconds"], 1200 / 20)

    def test_cache_reduces_voice_time(self):
        full = self._plan()["stages"]["voice"]
        half = self._plan(cached_chars=600, cached_scenes=2)["stages"]["voice"]
        none = self._plan(cached_chars=1200, cached_scenes=4)["stages"]["voice"]
        self.assertLess(half, full)
        self.assertEqual(none, 0.0)

    def test_bigger_frames_take_longer(self):
        self.assertGreater(self._plan(width=1080, height=1920)["stages"]["render"],
                           self._plan(width=720, height=1280)["stages"]["render"])

    def test_learning_moves_toward_measurements(self):
        before = self.rates.data["tts"]["kokoro"]["per_char"]
        self.rates.learn_voice("kokoro", 1000, 4, seconds=500.0, audio_seconds=70.0, pace=1.0)
        self.assertGreater(self.rates.data["tts"]["kokoro"]["per_char"], before)
        rbefore = self.rates.data["render"]["kinetic"]
        self.rates.learn_render("kinetic", 1080, 1920, frames=300, seconds=300.0)  # 1 s a frame: very slow
        self.assertGreater(self.rates.data["render"]["kinetic"], rbefore)
        self.rates.save()
        again = eta.Rates(self.rates.path)
        self.assertEqual(again.data["render"]["kinetic"], self.rates.data["render"]["kinetic"])

    def test_live_remaining_and_snapshot(self):
        clock = [1000.0]
        with mock.patch.object(eta.time, "time", lambda: clock[0]):
            live = eta.Live({"voice": 10.0, "timing": 1.0, "render": 20.0, "finish": 1.0})
            self.assertAlmostEqual(live.remaining(), 32.0, delta=0.01)
            clock[0] += 2.0
            live.progress(0.5)
            r1 = live.remaining()
            # blend of measured (2 s left) and prior (8 s left), plus 22 s of later stages
            self.assertGreater(r1, 22.0 + 2.0)
            self.assertLess(r1, 22.0 + 8.0)
            clock[0] += 1.0
            live.progress(0.9)
            r2 = live.remaining()
            self.assertLess(r2, r1)
            live.progress(0.1)  # progress never goes back
            self.assertEqual(live.fraction, 0.9)
            live.enter("timing")
            snap = live.snapshot()
            states = {s["key"]: s["state"] for s in snap["stages"]}
            self.assertEqual(states, {"voice": "done", "timing": "running", "visuals": "pending", "render": "pending",
                                  "finish": "pending"})
            self.assertAlmostEqual(snap["elapsed"], 3.0, places=1)
            self.assertGreater(snap["remaining"], 0)
            self.assertTrue(0 <= snap["overall"] < 1)


# ---------------------------------------------------------------------- sizes, palettes
class SizeAndPaletteTests(unittest.TestCase):
    def test_sizes(self):
        expect = {("9:16", 1080): (1080, 1920), ("16:9", 1080): (1920, 1080), ("1:1", 1080): (1080, 1080),
                  ("4:5", 1080): (1080, 1350), ("9:16", 720): (720, 1280), ("16:9", 720): (1280, 720),
                  ("1:1", 720): (720, 720), ("4:5", 720): (720, 900)}
        for (ratio, q), size in expect.items():
            self.assertEqual(size_for(ratio, q), size, ratio)
        for ratio in RATIOS:
            for q in (720, 1080):
                w, h = size_for(ratio, q)
                self.assertEqual((w % 2, h % 2), (0, 0))
                self.assertEqual(min(w, h), q)

    @staticmethod
    def _lum(hexstr: str) -> float:
        h = hexstr.lstrip("#")[:6]

        def ch(v):
            c = int(v, 16) / 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

        r, g, b = ch(h[0:2]), ch(h[2:4]), ch(h[4:6])
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def _contrast(self, a: str, b: str) -> float:
        la, lb = sorted((self._lum(a), self._lum(b)), reverse=True)
        return (la + 0.05) / (lb + 0.05)

    def test_palette_contrast(self):
        for name, p in PALETTES.items():
            for bg in (p["bg"], p["bg2"]):
                self.assertGreaterEqual(self._contrast(p["text"], bg), 4.5, f"{name}: text on {bg}")
            self.assertGreaterEqual(self._contrast(p["accent_text"], p["accent"]), 4.5, f"{name}: accent text")
            self.assertEqual(len(p["blobs"]), 3)
            self.assertGreaterEqual(len(p["badges"]), 3)


# ---------------------------------------------------------------------- jobs (pure parts)
@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class JobFormTests(unittest.TestCase):
    def setUp(self):
        from studio import jobs

        self.jobs = jobs

    def test_clean_form(self):
        f = self.jobs.clean_form({"ratio": "3:2", "quality": 900, "fps": 27, "pace": 5, "engine": "x",
                                  "palette": "nope", "style": "nope", "font": "Comic Sans", "handle": "h" * 100,
                                  "unknown": 1})
        self.assertEqual(f["ratio"], "9:16")
        self.assertEqual(f["quality"], 1080)
        self.assertEqual(f["fps"], 30)
        self.assertEqual(f["pace"], 2.0)
        self.assertEqual(f["engine"], "sarvam")
        self.assertEqual(f["palette"], "aurora")
        self.assertEqual(f["style"], "kinetic")
        self.assertEqual(f["font"], "Segoe UI")
        self.assertEqual(len(f["handle"]), 60)
        self.assertNotIn("unknown", f)
        g = self.jobs.clean_form({"ratio": "16:9", "quality": "720", "fps": "60", "pace": 0.1, "style": "slides"})
        self.assertEqual((g["ratio"], g["quality"], g["fps"], g["pace"], g["style"]), ("16:9", 720, 60, 0.5, "slides"))
        self.assertEqual(self.jobs.clean_form({"fps": "25"})["fps"], 25)
        self.assertEqual(self.jobs.clean_form({"visuals": "templates"})["visuals"], "templates")
        self.assertEqual(self.jobs.clean_form({"visuals": "nope"})["visuals"], "style")

    def test_voice_key(self):
        base = self.jobs.clean_form({"engine": "sarvam", "voice": "shubh", "model": "bulbul:v3", "pace": 1.0})
        k = self.jobs.voice_key(base, "hello")
        self.assertEqual(k, self.jobs.voice_key(dict(base), "hello"))
        self.assertNotEqual(k, self.jobs.voice_key({**base, "voice": "ritu"}, "hello"))
        self.assertNotEqual(k, self.jobs.voice_key({**base, "pace": 1.2}, "hello"))
        self.assertNotEqual(k, self.jobs.voice_key(base, "hello!"))
        self.assertNotEqual(k, self.jobs.voice_key({**base, "model": "bulbul:v4-flash"}, "hello"))
        local = self.jobs.clean_form({"engine": "kokoro", "voice": "hf_alpha", "model": "bulbul:v3"})
        self.assertEqual(self.jobs.voice_key(local, "hi"), self.jobs.voice_key({**local, "model": "other"}, "hi"))


# ---------------------------------------------------------------------- sarvam (mocked)
class _FakeResponse:
    def __init__(self, payload: dict):
        self.body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class SarvamTests(unittest.TestCase):
    def test_success_writes_audio_and_sends_fields(self):
        wav = b"RIFF\x24\x00\x00\x00WAVEfmt fake"
        seen = {}

        def fake_urlopen(req, timeout=None):
            seen["req"] = req
            return _FakeResponse({"request_id": "r1", "audios": [base64.b64encode(wav).decode()]})

        with tempfile.TemporaryDirectory() as d, \
                mock.patch("studio.tts.sarvam.urllib.request.urlopen", fake_urlopen):
            out = Path(d) / "s01.wav"
            sarvam.synth("नमस्ते", out, key="KEY123", model="bulbul:v3", speaker="shubh", language="hi-IN", pace=3.0)
            self.assertEqual(out.read_bytes(), wav)
        req = seen["req"]
        self.assertEqual(req.get_header("Api-subscription-key"), "KEY123")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["text"], "नमस्ते")
        self.assertEqual(body["language_code"], "hi-IN")
        self.assertEqual(body["model"], "bulbul:v3")
        self.assertEqual(body["speaker"], "shubh")
        self.assertEqual(body["pace"], 2.0)  # clamped to Sarvam's 0.5-2.0

    def test_403_is_a_friendly_key_error(self):
        def fake_urlopen(req, timeout=None):
            body = json.dumps({"error": {"message": "bad key", "code": "invalid_api_key_error"}}).encode()
            raise urllib.error.HTTPError(sarvam.URL, 403, "Forbidden", {}, io.BytesIO(body))

        with tempfile.TemporaryDirectory() as d, \
                mock.patch("studio.tts.sarvam.urllib.request.urlopen", fake_urlopen), \
                mock.patch("studio.tts.sarvam.time.sleep") as sleep:
            with self.assertRaises(sarvam.SarvamError) as cm:
                sarvam.synth("hi", Path(d) / "x.wav", key="bad", model="bulbul:v3", speaker="shubh",
                             language="en-IN")
            self.assertIn("refused the API key", str(cm.exception))
            sleep.assert_not_called()  # a key error is not retried

    def test_missing_key_and_too_long(self):
        with self.assertRaises(sarvam.SarvamError):
            sarvam.synth("hi", Path("x.wav"), key="", model="bulbul:v3", speaker="shubh", language="en-IN")
        with self.assertRaises(sarvam.SarvamError):
            sarvam.synth("a" * (sarvam.MAX_CHARS + 1), Path("x.wav"), key="k", model="bulbul:v3", speaker="shubh",
                         language="en-IN")


# ---------------------------------------------------------------------- render smoke
@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class RenderSmokeTests(unittest.TestCase):
    def test_still_for_each_style(self):
        scenes = [{"text": "Sunlight is energy. धूप ऊर्जा है।", "heading": "Sunlight",
                   "sentences": ["Sunlight is energy.", "धूप ऊर्जा है।"]},
                  {"text": "Panels make current.", "heading": "", "sentences": ["Panels make current."]}]
        plan = timeline.build(scenes, [2.0, 1.5], [[], []], "")
        with tempfile.TemporaryDirectory() as d:
            for style, ratio in (("kinetic", "9:16"), ("slides", "16:9"), ("minimal", "1:1")):
                w, h = size_for(ratio, 720)
                p = dict(plan, width=w, height=h, fps=30, style=style, palette="aurora", font="Segoe UI",
                         title="", handle="@test")
                plan_path = Path(d) / f"plan_{style}.json"
                plan_path.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
                png = Path(d) / f"{style}.png"
                env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
                r = subprocess.run([sys.executable, "-m", "studio.render", str(plan_path), "--preview", "1.0",
                                    "--png", str(png)], cwd=str(ROOT), env=env, capture_output=True, text=True,
                                   timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr[-800:])
                self.assertTrue(png.exists(), style)
                head = png.read_bytes()[:24]
                self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", head[16:24]), (w, h), style)


if __name__ == "__main__":
    unittest.main()
