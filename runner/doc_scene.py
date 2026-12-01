"""The Manim side of a documentary build: AppExplainer rendering one span of segments as a silent clip
whose segments end on exactly the frames the timeline (pipeline/timeline.py) gives them.

Runs inside the engine Python, started by the pipeline:

    set LAVG_PROJECT=C:\\path\\to\\project
    set LAVG_TIMELINE=C:\\path\\to\\project\\build\\doc\\<quality>\\timeline.json
    set LAVG_SEGMENTS=s02_rule,s03_proof
    python -m manim render --disable_caching -r 1280,720 --fps 30 --media_dir <...> runner\\doc_scene.py DocExplainer

Differences from the single-scene render (runner/app_scene.py), all for a clip that is cut in with
Blender shots and stills by FFmpeg afterwards:
  - only the span's segments; a segment's "hold" waits before its narration starts;
  - no caption box, header or logo: the composer adds those over every clip alike (SRT now, burned-in
    captions later), so Manim, Blender and stills look the same;
  - each segment ends on its timeline frame, its fade-out inside its own tail, and no closing fade;
  - --disable_caching keeps renderer.time equal to the frames written, which the timing relies on.
The engine files stay untouched.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT / "runner"), str(ROOT / "engine"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app_scene import AppExplainer  # noqa: E402
from look import fit  # noqa: E402
from manim import DOWN, LEFT, RIGHT, UP, FadeOut, Group, Mobject, VGroup  # noqa: E402

FADE_S = 0.4


class DocExplainer(AppExplainer):
    def setup(self):
        super().setup()
        tl = json.loads(Path(os.environ["LAVG_TIMELINE"]).read_text(encoding="utf-8"))
        self.fps = tl["fps"]
        self.tl = {s["id"]: s for s in tl["segments"]}
        wanted = [s for s in os.environ.get("LAVG_SEGMENTS", "").split(",") if s]
        if wanted:
            self.script = dict(self.script)
            self.script["segments"] = [s for s in self.script["segments"] if s["id"] in wanted]
            if [s["id"] for s in self.script["segments"]] != wanted:
                raise SystemExit(f"LAVG_SEGMENTS names segments the script does not have, or out of order: {wanted}")
        self.span_start = self.tl[self.script["segments"][0]["id"]]["start"]

    # the composer draws these over every clip
    def add_brand(self):
        pass

    def set_caption(self, text):
        pass

    # ------------------------------------------------------------ frame-exact timing
    def frames_now(self) -> int:
        return round(self.renderer.time * self.fps)

    def wait_frames(self, n: int):
        """Exactly n more frames (Manim makes ceil(run_time * fps) frames for an animation)."""
        if n >= 1:
            self.wait((n - 0.5) / self.fps)

    def until(self, local_frame: int):
        self.wait_frames(local_frame - self.frames_now())

    def construct(self):
        ticker = Mobject()   # the scene clock: blinking and the narrator's lips read it
        ticker.add_updater(lambda mob, dt: setattr(self, "clock", self.clock + dt))
        self.add(ticker)
        kept = VGroup()
        for seg in self.script["segments"]:
            t = self.tl[seg["id"]]
            seg_start = t["start"] - self.span_start
            seg_end = t["end"] - self.span_start
            if self.frames_now() > seg_start + 1:
                print(f"LAVG-WARN {seg['id']} starts {self.frames_now() - seg_start} frames late "
                      f"(the segment before it runs past its narration; give it a longer tail)", flush=True)
            self.until(seg_start + t["narration_start"])     # "hold": time before the narration starts
            self.begin(seg)
            built = [self.build(v) for v in seg.get("visual", [])]
            mobs = VGroup(*[b[0] for b in built])
            if seg.get("layout") == "split" and len(built) > 1:
                fit(built[0][0], 6.2, 5.6).move_to(LEFT * 3.25)
                right = VGroup(*[b[0] for b in built[1:]]).arrange(DOWN, buff=0.4)
                fit(right, 5.8, 5.6).move_to(RIGHT * 3.4)
            elif seg.get("layout") == "row" and len(built) > 1:
                mobs.arrange(RIGHT, buff=0.9)
                fit(mobs, 12.4, 5.6)
            elif len(mobs):   # no caption box in this mode: the pieces may use the lower part of the frame
                mobs.arrange(DOWN, buff=0.38)
                top = 3.3 if not len(kept) else kept.get_bottom()[1] - 0.35
                fit(mobs, 12.4, top + 2.6)
                mobs.move_to(UP * ((top - 2.6) / 2))
            for part, k, how in sorted([r for b in built for r in b[1]], key=lambda r: r[1]):
                self.at(k)
                self.reveal(part, how)
            if seg.get("keep"):
                kept.add(*mobs)
                self.until(seg_end)
                continue
            gone = Group(*mobs, *kept)
            fade = round(FADE_S * self.fps)
            if len(gone) and seg_end - self.frames_now() > fade:
                self.until(seg_end - fade)
                self.play(FadeOut(gone), run_time=(fade - 0.5) / self.fps)
            elif len(gone):
                self.remove(*gone)
            self.until(seg_end)
            kept = VGroup()
            late = self.frames_now() - seg_end
            if late > 1:
                print(f"LAVG-WARN {seg['id']} runs {late} frames past its timeline end", flush=True)
        print("LAVG-RENDERED", flush=True)
