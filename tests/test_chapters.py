"""AI scenes drawn by several Claude agents at once: chapter splitting, prompts, ETA, fallback pages."""
import json
import tempfile
import unittest
from pathlib import Path

from studio import eta, visuals


def fake_timing(counts, title="T"):
    scenes, t = [], 2.2
    for i, n in enumerate(counts):
        sents = []
        for j in range(n):
            sents.append({"text": f"Scene {i} sentence {j}.", "start": t, "end": t + 3.0,
                          "words": [{"text": "Scene", "start": t, "end": t + 0.5}]})
            t += 3.0
        scenes.append({"index": i, "heading": f"Heading {i}" if i % 2 == 0 else "", "start": sents[0]["start"],
                       "end": sents[-1]["end"], "sentences": sents})
        t += 0.45
    return {"width": 1920, "height": 1080, "fps": 30, "duration": t + 0.8, "ratio": "16:9", "title": title,
            "title_end": 2.2, "header": "", "handle": "", "palette": "night", "scenes": scenes}


class ChapterSplit(unittest.TestCase):
    def test_short_video_is_one_chapter(self):
        self.assertEqual(visuals.chapters([3, 4, 5], 6), [(0, 3)])
        self.assertEqual(visuals.chapters([20], 6), [(0, 1)])

    def test_one_agent_is_one_chapter_until_too_long(self):
        self.assertEqual(visuals.chapters([5] * 6, 1), [(0, 6)])  # 30 sentences
        self.assertEqual(len(visuals.chapters([5] * 12, 1)), 2)  # 60 sentences: capped at 30 a chapter

    def test_medium_video_uses_the_agents(self):
        chs = visuals.chapters([6] * 11, 6)  # 66 sentences (like the 5-minute Real Numbers)
        self.assertEqual(len(chs), 6)
        sizes = [6 * (b - a) for a, b in chs]
        self.assertTrue(all(s >= 6 for s in sizes))

    def test_chapters_cover_every_scene_in_order(self):
        for counts in ([1] * 50, [7, 2, 9, 30, 1, 1, 4], [4] * 180, [40, 40]):
            for par in (1, 2, 4, 6, 12):
                chs = visuals.chapters(counts, par)
                self.assertEqual(chs[0][0], 0)
                self.assertEqual(chs[-1][1], len(counts))
                for (a, b), (c, d) in zip(chs, chs[1:]):
                    self.assertEqual(b, c)
                    self.assertLess(a, b)

    def test_hour_long_video_caps_chapter_size(self):
        counts = [6] * 120  # 720 sentences, about an hour
        chs = visuals.chapters(counts, 6)
        self.assertGreaterEqual(len(chs), 24)
        self.assertTrue(all(sum(counts[a:b]) <= visuals.CHAPTER_MAX for a, b in chs))

    def test_chapter_info_times(self):
        t = fake_timing([3, 3, 3, 3])
        chs = [(0, 2), (2, 4)]
        a, b = visuals.chapter_info(t, chs, 0), visuals.chapter_info(t, chs, 1)
        self.assertEqual(a["start"], 0.0)
        self.assertEqual(a["end"], t["scenes"][2]["start"])
        self.assertEqual(b["start"], t["scenes"][2]["start"])
        self.assertEqual(b["end"], t["duration"])
        self.assertEqual((b["first"], b["last"], b["sentences"]), (2, 3, 6))


class ChapterPrompts(unittest.TestCase):
    def test_prompt_lists_only_its_scenes(self):
        t = fake_timing([3, 3, 3, 3])
        chap = visuals.chapter_info(t, [(0, 2), (2, 4)], 1)
        p = visuals._user_prompt(t, Path("."), chap)
        self.assertIn("CHAPTER 2 OF 2", p)
        self.assertIn("S(2,0)", p)
        self.assertNotIn("S(0,0)", p)
        self.assertIn("Heading 0", p)  # the whole video's outline, for context

    def test_single_chapter_prompt_is_the_whole_video(self):
        t = fake_timing([3, 3])
        chap = visuals.chapter_info(t, [(0, 2)], 0)
        p = visuals._user_prompt(t, Path("."), chap)
        self.assertNotIn("CHAPTER", p)
        self.assertIn("S(0,0)", p)
        self.assertIn("S(1,2)", p)

    def test_stills_only_for_the_chapter(self):
        t = fake_timing([3, 3, 3])
        chap = visuals.chapter_info(t, [(0, 1), (1, 3)], 1)
        times = visuals.default_times(t, chap)
        self.assertTrue(all(t["scenes"][1]["start"] <= x < t["duration"] for x in times))
        self.assertEqual(len(times), 6)

    def test_fallback_scene_names_each_scene(self):
        t = fake_timing([2, 2, 2])
        chap = visuals.chapter_info(t, [(0, 1), (1, 3)], 1)
        js = visuals.fallback_scene(t, chap)
        self.assertIn("K.heading", js)
        self.assertIn("Heading 2", js)
        self.assertIn("Scene 1 sentence 0", js)  # scene 1 has no heading: its first words
        self.assertNotIn("Heading 0", js)

    def test_prepare_writes_chapter_and_cache_keys_differ(self):
        t = fake_timing([3, 3])
        plan = {k: t[k] for k in ("width", "height", "fps", "duration", "scenes")}
        plan["title_end"] = 2.2
        form = {"ratio": "16:9"}
        chs = [(0, 1), (1, 2)]
        with tempfile.TemporaryDirectory() as d:
            c1, c2 = visuals.chapter_info(t, chs, 0), visuals.chapter_info(t, chs, 1)
            visuals.prepare(Path(d) / "ch02", plan, form, "T", c2)
            self.assertEqual(json.loads((Path(d) / "ch02" / "chapter.json").read_text())["first"], 1)
            self.assertNotEqual(visuals.cache_key(plan, form, "T", c1), visuals.cache_key(plan, form, "T", c2))


class ParallelEstimate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rates = eta.Rates(Path(self.tmp.name) / "stats.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parallel_agents_finish_sooner(self):
        one = self.rates.visuals_seconds(60)
        six = self.rates.visuals_seconds([10] * 6, 6)
        self.assertLess(six, one)
        v = self.rates.data["visuals"]
        self.assertAlmostEqual(six, v["fixed"] + 10 * v["per_sentence"])

    def test_more_chapters_than_agents_queue(self):
        v = self.rates.data["visuals"]
        per = v["fixed"] + 30 * v["per_sentence"]
        self.assertAlmostEqual(self.rates.visuals_seconds([30] * 24, 6), 4 * per)

    def test_plan_uses_chapters(self):
        args = dict(engine="sarvam", chars=1200, scenes=4, cached_chars=0, cached_scenes=0, pace=1.0, title=True,
                    style="kinetic", width=1080, height=1920, fps=30, ai=True, sentences=60)
        single = self.rates.plan(**args)["stages"]["visuals"]
        par = self.rates.plan(**args, chapters=[10] * 6, parallel=6)["stages"]["visuals"]
        self.assertLess(par, single)


if __name__ == "__main__":
    unittest.main()
