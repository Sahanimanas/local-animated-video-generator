"""Long videos: template-mode chapters, the overlapped pipeline (voice -> draw -> record per chapter), its estimate,
parallel Sarvam voicing. The end-to-end test fakes the voice and Claude but records and joins for real.

    .venv-app\\Scripts\\python -m unittest tests.test_long_video -v
"""
import array
import json
import math
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from studio import audio as au
from studio import eta, jobs, settings, visuals
from studio.render import browser as br

from test_chapters import fake_timing


class TemplateChapters(unittest.TestCase):
    def test_about_five_minutes_a_chapter(self):
        secs = [30.0] * 120  # one hour in 30 s scenes
        chs = visuals.chapters_by_seconds(secs)
        self.assertEqual(len(chs), 12)
        self.assertEqual(chs[0][0], 0)
        self.assertEqual(chs[-1][1], 120)
        self.assertTrue(all(a < b for a, b in chs))
        self.assertTrue(all(b == c for (_, b), (c, _) in zip(chs, chs[1:])))

    def test_short_video_is_one_chapter(self):
        self.assertEqual(visuals.chapters_by_seconds([20.0, 30.0]), [(0, 2)])
        self.assertEqual(visuals.chapters_by_seconds([]), [])

    def test_mode(self):
        data = {"template_minutes": 10}
        self.assertEqual(visuals.mode_for("ai", 9 * 60, data), "free")
        self.assertEqual(visuals.mode_for("ai", 10 * 60, data), "templates")
        self.assertEqual(visuals.mode_for("templates", 30, data), "templates")
        self.assertEqual(visuals.mode_for("ai", 3600, {"template_minutes": 0}), "free")  # 0 = never

    def test_settings_clamp(self):
        self.assertEqual(settings.template_minutes({"template_minutes": "x"}), 10)
        self.assertEqual(settings.sarvam_parallel({"sarvam_parallel": 99}), 8)
        self.assertEqual(settings.sarvam_parallel({}), 4)
        self.assertEqual(settings.claude_parallel({"claude_parallel": None}), 6)


class PartialTiming(unittest.TestCase):
    def test_chapter_end_before_the_next_scene_is_timed(self):
        t = fake_timing([2, 2, 2])
        chs = [(0, 1), (1, 3)]
        partial = {**t, "scenes": t["scenes"][:1]}
        self.assertAlmostEqual(visuals.chapter_info(partial, chs, 0)["end"], t["scenes"][1]["start"], places=2)
        self.assertEqual(visuals.chapter_info(t, chs, 1)["end"], t["duration"])

    def test_cache_key_ignores_the_rest_of_the_video(self):
        t = fake_timing([2, 2, 2])
        plan = {k: t[k] for k in ("width", "height", "fps", "duration", "scenes")}
        plan["title_end"] = 2.2
        form = {"ratio": "16:9"}
        chs = [(0, 1), (1, 3)]
        c1 = visuals.chapter_info(t, chs, 0)
        partial = {**plan, "scenes": plan["scenes"][:1], "duration": 99.0, "outline": ["a", "b", "c"]}
        self.assertEqual(visuals.cache_key(plan, form, "T", c1), visuals.cache_key(partial, form, "T", c1))
        self.assertNotEqual(visuals.cache_key(plan, form, "T", c1), visuals.cache_key(plan, form, "T", c1, "free", "opus"))

    def test_outline_in_the_prompt(self):
        t = fake_timing([2, 2, 2])
        t["outline"] = ["Intro", "Middle part", "The end"]
        chap = visuals.chapter_info(t, [(0, 1), (1, 3)], 1)
        p = visuals._user_prompt(t, Path("."), chap)
        self.assertIn("2: The end", p)


class PipelineEstimate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rates = eta.Rates(Path(self.tmp.name) / "stats.json")

    def tearDown(self):
        self.tmp.cleanup()

    def _plan(self, **kw):
        args = dict(engine="sarvam", chars=50000, scenes=120, cached_chars=0, cached_scenes=0, pace=1.0, title=True,
                    style="kinetic", width=1920, height=1080, fps=25, ai=True, sentences=720,
                    chapters=[60] * 12, parallel=4, mode="templates", chapter_audio=[300.0] * 12)
        args.update(kw)
        return self.rates.plan(**args)

    def test_overlap_beats_the_sum(self):
        p = self._plan()
        st = p["stages"]
        voice = st["voice"]
        draw = sum(self.rates.chapter_seconds(60, "templates") for _ in range(12)) / 4
        rate = self.rates.data["render"]["html-tpl"]
        record = 3600 * 25 * rate * 1920 * 1080 / 1e6
        self.assertLess(p["total"], voice + draw + record)
        self.assertGreaterEqual(p["total"], max(voice, record))

    def test_templates_faster_than_free_form(self):
        free = self._plan(mode="free", chapters=[30] * 24, chapter_audio=[150.0] * 24)["total"]
        self.assertLess(self._plan()["total"], free)

    def test_720p_and_25fps_record_faster(self):
        self.assertLess(self._plan(width=1280, height=720)["stages"]["render"] + 0,
                        self._plan()["stages"]["render"] + self._plan()["stages"]["visuals"] + 1)
        self.assertLess(self.rates.render_seconds("html", 1920, 1080, 25, 600), self.rates.render_seconds("html", 1920, 1080, 30, 600))

    def test_parallel_voice(self):
        one = self.rates.voice_seconds("sarvam", 50000, 120, 1)
        four = self.rates.voice_seconds("sarvam", 50000, 120, 4)
        self.assertLess(four, one / 3)

    def test_learn_voice_undoes_parallel(self):
        r = self.rates.data["tts"]["sarvam"]
        before = r["per_char"]
        secs = self.rates.voice_seconds("sarvam", 10000, 20, 4)
        self.rates.learn_voice("sarvam", 10000, 20, secs, 700.0, 1.0, parallel=4)
        self.assertAlmostEqual(r["per_char"], before, places=4)

    def test_learn_templates(self):
        v = self.rates.data["templates"]
        self.rates.learn_templates(60, 300.0)
        self.assertGreater(v["fixed"] + 60 * v["per_sentence"], 40 + 60 * 1.2)


class ParallelSarvam(unittest.TestCase):
    """Sarvam scenes go out several at once, in script order, each reported ready as it lands."""

    def test_voices_at_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            form = jobs.clean_form({"script": "\n\n".join(f"Scene number {i} is here." for i in range(8)),
                                    "engine": "sarvam"})
            job = jobs.Job(form, root)
            job.dir.mkdir(parents=True)
            from studio import eta as _eta

            job.live = _eta.Live({"voice": 1, "timing": 1, "visuals": 0, "render": 1, "finish": 1})
            mgr = jobs.Manager.__new__(jobs.Manager)
            mgr.rates = eta.Rates(root / "stats.json")
            live, peak, ready = [0], [0], []
            lock = threading.Lock()

            def synth(text, out, **kw):
                with lock:
                    live[0] += 1
                    peak[0] = max(peak[0], live[0])
                time.sleep(0.15)
                au.write(out, au.silence(0.5))
                with lock:
                    live[0] -= 1
                return out

            data = {"sarvam_api_key": "k", "sarvam_parallel": 4}
            with mock.patch.object(jobs, "CACHE", root / "cache"), mock.patch.object(jobs.sarvam, "synth", synth):
                t0 = time.time()
                wavs = mgr._voice(job, data, on_ready=ready.append)
                took = time.time() - t0
            self.assertEqual(peak[0], 4)
            self.assertEqual(sorted(ready), list(range(8)))
            self.assertTrue(all(w.exists() for w in wavs))
            self.assertLess(took, 8 * 0.15 * 0.7)


def _tone(seconds: float) -> array.array:
    n = int(seconds * au.RATE)
    return array.array("h", (int(6000 * math.sin(2 * math.pi * 220 * i / au.RATE)) if (i // 4800) % 3 else 0
                             for i in range(n)))


@unittest.skipUnless(any(Path(p).exists() for p in br.BROWSERS), "no Edge or Chrome installed")
class PipelineEndToEnd(unittest.TestCase):
    """The real pipeline with a fake voice and a fake Claude: chapters drawn as they are voiced, recorded in pieces by
    several browsers, a page that breaks while recording swapped for heading cards, the pieces joined with the
    narration into one video of the right length."""

    def test_pipeline(self):
        ff = settings.ffmpeg()
        if not ff:
            self.skipTest("no FFmpeg")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = "# Test video\n\n" + "\n\n".join(
                f"Scene {i} starts here. It says a second thing. And then a third." for i in range(4))
            form = jobs.clean_form({"script": script, "ratio": "16:9", "quality": 720, "fps": 25, "engine": "sarvam",
                                    "visuals": "ai"})
            data = {**settings.load(), "claude_parallel": 2, "template_minutes": 0, "encoder": "libx264",
                    "output_dir": str(root), "sarvam_api_key": "k"}
            mgr = jobs.Manager.__new__(jobs.Manager)
            mgr.rates = eta.Rates(root / "stats.json")
            job = jobs.Job(form, root)
            order: list[str] = []

            def fake_voice(mgr_, job_, data_, on_ready=None, stopped=lambda: False):
                wavs = []
                for i, sc in enumerate(job_.script.scenes):
                    w = jobs.CACHE / f"{jobs.voice_key(job_.form, sc.text)}.wav"
                    w.parent.mkdir(parents=True, exist_ok=True)
                    au.write(w, _tone(2.0))
                    wavs.append(w)
                    order.append(f"voiced {i}")
                    on_ready and on_ready(i)
                    time.sleep(1.0)
                return wavs

            def fake_draw(vdir, plan, form_, title, chs, k, data_, *, mode, system, on_log, register, cancelled):
                t = visuals.timing(plan, form_, title)
                chap = visuals.chapter_info(t, chs, k)
                cdir = visuals.chapter_dir(vdir, k)
                index = visuals.prepare(cdir, plan, form_, title, chap)
                order.append(f"drawn {k} with {len(plan['scenes'])} scenes timed")
                js = "".join(f'K.heading("Chapter {k + 1} scene {i}", {{ at: K.S({i}, 0), box: K.layout.main }});\n'
                             for i in range(chap["first"], chap["last"] + 1))
                if k == 1:  # breaks only while recording, as a page can
                    js += 'K.every(t => { if (t > K.S(%d, 1)) throw new Error("boom"); });\n' % chap["first"]
                (cdir / "scene.js").write_text(js, encoding="utf-8")
                return {"index": str(index), "start": chap["start"], "sentences": chap["sentences"], "seconds": 1.0,
                        "cached": False, "fallback": False, "mode": mode}

            with mock.patch.object(jobs, "CACHE", root / "cache"), \
                    mock.patch.object(settings, "load", return_value=data), \
                    mock.patch.object(visuals, "claude_exe", return_value="claude"), \
                    mock.patch.object(visuals, "CHAPTER_MIN", 3), \
                    mock.patch.object(visuals, "draw_chapter", fake_draw), \
                    mock.patch.object(jobs, "PIECE_FRAMES", 80), \
                    mock.patch.object(jobs.Manager, "_voice", fake_voice):
                job.estimate = mgr.estimate(form)
                self.assertEqual(job.estimate["chapters"], 2)
                mgr._run(job)
            log = "\n".join(job.log)
            self.assertEqual(job.status, "done", job.error + "\n" + log)
            # chapter 1 was drawn before the last scene was voiced, from the scenes timed so far
            self.assertLess(order.index("drawn 0 with 2 scenes timed"), order.index("voiced 3"))
            self.assertIn("The page broke while recording", log)
            self.assertIn("headings only", log)
            plan = json.loads((job.dir / "plan.json").read_text(encoding="utf-8"))
            self.assertEqual(len(plan["pages"]), 2)
            frames = math.ceil(plan["duration"] * 25)
            probe = settings.ffprobe()
            if probe:
                r = subprocess.run([probe, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                                    "stream=nb_read_frames", "-of", "csv=p=0", job.video], capture_output=True, text=True)
                self.assertEqual(int(r.stdout.strip()), frames)
                a = subprocess.run([probe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name",
                                    "-of", "csv=p=0", job.video], capture_output=True, text=True)
                self.assertEqual(a.stdout.strip(), "aac")
            self.assertFalse((job.dir / "_segments").exists())
            self.assertGreater(mgr.rates.data["render"]["html"], 0)


if __name__ == "__main__":
    unittest.main()
