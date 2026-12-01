"""Unit tests for the documentary pipeline's pure parts: the frame timeline, jobs and their cache keys,
FFmpeg command building and subtitles. No Blender, FFmpeg or Manim.

    .venv-app\\Scripts\\python -m unittest discover -s tests -p "test_*.py"
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core import scriptmodel as sm  # noqa: E402
from compose import ffmpeg as F  # noqa: E402
from pipeline import plan as P  # noqa: E402
from pipeline import timeline as T  # noqa: E402


def doc_script():
    s = sm.template("Doc")
    s["mode"] = "documentary"
    s["segments"][1]["source"] = "blender"
    s["segments"][1]["visual"] = []
    s["segments"][1]["scene"] = {"template": "artifact_turntable", "params": {"spin": 30},
                                 "shots": [{"camera": "push_in", "target": "artifact", "at": 0},
                                           {"camera": "orbit", "target": "scene", "at": 1}],
                                 "events": [{"do": "label", "target": "artifact", "text": "Amphora", "at": 1}]}
    return s


def narration_for(script, seconds=4.0):
    durations = {seg["id"]: seconds for seg in script["segments"]}
    cues = {seg["id"]: [i / len(seg["say"]) for i in range(len(seg["say"]))] for seg in script["segments"]}
    return durations, cues


class Timeline(unittest.TestCase):
    def test_frames_follow_narration_and_tail(self):
        s = doc_script()
        d, c = narration_for(s, 4.0)
        tl = T.build(s, fps=30, durations=d, cues=c)
        first = tl["segments"][0]
        self.assertEqual(first["start"], 0)
        self.assertEqual(first["frames"], round((4.0 + 0.35) * 30))
        self.assertEqual(first["cues"][0], 0)
        self.assertEqual(first["narration_end"], 120)
        for a, b in zip(tl["segments"], tl["segments"][1:]):   # back to back, no gaps
            self.assertEqual(a["end"], b["start"])
        self.assertEqual(tl["frames"], tl["segments"][-1]["end"])

    def test_no_drift_over_many_segments(self):
        s = sm.template("Long")
        seg = s["segments"][1]
        s["segments"] = [dict(seg, id=f"s{i:03d}") for i in range(300)]
        d = {x["id"]: 1.0 / 3 for x in s["segments"]}     # a third of a second: never a whole frame count
        c = {x["id"]: [i / len(x["say"]) for i in range(len(x["say"]))] for x in s["segments"]}
        tl = T.build(s, fps=30, durations=d, cues=c)
        exact = 300 * (1 / 3 + 0.35)
        self.assertEqual(tl["frames"], round(exact * 30))
        self.assertTrue(all(abs(x["frames"] - (1 / 3 + 0.35) * 30) <= 1 for x in tl["segments"]))

    def test_hold_delays_the_narration(self):
        s = doc_script()
        s["segments"][1]["hold"] = 1.0
        d, c = narration_for(s, 2.0)
        t = T.by_id(T.build(s, fps=30, durations=d, cues=c))[s["segments"][1]["id"]]
        self.assertEqual(t["narration_start"], 30)
        self.assertEqual(t["cues"][0], 30)
        # rounded on the running total, so a segment may be a frame longer or shorter than its own length
        self.assertLessEqual(abs(t["frames"] - (1.0 + 2.0 + 0.35) * 30), 1)

    def test_missing_narration_is_an_error_unless_estimated(self):
        s = doc_script()
        with self.assertRaises(T.TimelineError):
            T.build(s, fps=30, durations={}, cues={})
        tl = T.build(s, fps=30, durations={}, cues={}, allow_estimate=True)
        self.assertTrue(all(x["estimated"] for x in tl["segments"]))


class Jobs(unittest.TestCase):
    def setUp(self):
        self.s = doc_script()
        d, c = narration_for(self.s)
        self.tl = T.build(self.s, fps=15, durations=d, cues=c)

    def test_one_job_per_source_run(self):
        jobs = P.jobs(self.s, self.tl, "preview")
        self.assertEqual([j.source for j in jobs], ["manim", "blender", "manim", "manim"])
        self.assertEqual(sum(j.frames for j in jobs), self.tl["frames"])
        self.assertTrue(jobs[1].gpu and not jobs[0].gpu)

    def test_keep_joins_manim_segments(self):
        self.s["segments"][2]["keep"] = True
        jobs = P.jobs(self.s, self.tl, "preview")
        self.assertEqual([j.segments for j in jobs][-1], [self.s["segments"][2]["id"], self.s["segments"][3]["id"]])

    def test_key_changes_only_for_the_edited_segment(self):
        before = {j.id: j.key for j in P.jobs(self.s, self.tl, "preview")}
        self.s["segments"][3]["show"] = "A different caption"
        after = {j.id: j.key for j in P.jobs(self.s, self.tl, "preview")}
        changed = [k for k in before if before[k] != after[k]]
        self.assertEqual(changed, [self.s["segments"][3]["id"]])
        other = {j.id: j.key for j in P.jobs(self.s, self.tl, "720p")}
        self.assertTrue(all(other[k] != after[k] for k in after))

    def test_cache_records_and_prunes(self):
        with tempfile.TemporaryDirectory() as d:
            cache = P.Cache(Path(d))
            jobs = P.jobs(self.s, self.tl, "preview")
            self.assertFalse(cache.fresh(jobs[0]))
            cache.path(jobs[0]).write_bytes(b"x")
            cache.record(jobs[0])
            self.assertTrue(P.Cache(Path(d)).fresh(jobs[0]))
            (Path(d) / "old.mp4").write_bytes(b"x")
            gone = cache.prune(jobs)
            self.assertEqual([g.name for g in gone], ["old.mp4"])

    def test_fps_follows_the_script_for_final_builds(self):
        s = doc_script()
        self.assertEqual(P.fps_for(s, "720p"), 30)       # no "fps": the quality's own
        s["fps"] = 24
        self.assertEqual(P.fps_for(s, "720p"), 24)
        self.assertEqual(P.fps_for(s, "1080p"), 24)
        self.assertEqual(P.fps_for(s, "preview"), 15)    # previews stay quick

    def test_documentary_detection(self):
        self.assertTrue(P.is_documentary(self.s))
        self.assertFalse(P.is_documentary(sm.template()))


class Commands(unittest.TestCase):
    def test_conform_pads_short_clips_and_cuts_to_length(self):
        cmd = F.conform_cmd("ffmpeg", Path("a.mp4"), Path("b.mp4"), 854, 480, 15, 100, have=97)
        vf = cmd[cmd.index("-vf") + 1]
        self.assertIn("tpad=stop_mode=clone:stop=3", vf)
        self.assertEqual(cmd[cmd.index("-frames:v") + 1], "100")
        self.assertIn("-an", cmd)

    def test_kenburns_moves(self):
        for m in F.MOTIONS:
            f = F.kenburns_filter(1280, 720, 30, 90, m)
            self.assertIn("zoompan=", f)
            self.assertIn("d=90:s=1280x720:fps=30", f)

    def test_final_maps_video_audio_and_subtitles(self):
        cmd = F.final_cmd("ffmpeg", Path("c.txt"), Path("n.wav"), Path("o.mp4"), "preview", Path("s.srt"))
        self.assertEqual(cmd[cmd.index("-f") + 1], "concat")
        self.assertIn("2:s", cmd)
        self.assertIn("mov_text", cmd)

    def test_srt_has_one_cue_per_sentence(self):
        s = doc_script()
        d, c = narration_for(s, 3.0)
        tl = T.build(s, fps=30, durations=d, cues=c)
        text = F.srt(s, tl)
        self.assertEqual(text.count(" --> "), sum(len(x["say"]) for x in s["segments"]))
        self.assertIn("00:00:00,000 --> ", text)


if __name__ == "__main__":
    unittest.main()
