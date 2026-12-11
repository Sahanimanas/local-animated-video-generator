"""Still frames recorded once (studio/render/browser.py: Recorder.frame, segment_html's @@DEDUP) and the kit's
ambient motion sampled at TIMING.ambient_fps (studio/scenes/kit.js). Needs Edge or Chrome; the segment tests
also FFmpeg.

    .venv-app\\Scripts\\python -m unittest tests.test_dedup -v
"""
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.render import browser as br  # noqa: E402

HAS_BROWSER = any(Path(p).exists() for p in br.BROWSERS)
W, H, FPS = 320, 180, 30

# a contract page; window.SEEK(t, box) draws frame t (set per test), BODY is extra markup
PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:100vw;height:100vh;overflow:hidden;background:#000}
#b{position:absolute;top:40px;left:0;width:100px;height:100px;background:#fff}</style></head><body>
<div id="b"></div>%(body)s<script>
window.__errors=[];addEventListener("error",e=>__errors.push(String(e.message)));
const b=document.getElementById("b");window.__duration=2;
const SEEK=%(seek)s;
window.__seek=t=>{SEEK(t,b);return new Promise(r=>requestAnimationFrame(()=>r()))};
window.__ready=document.fonts.ready.then(()=>__seek(0));
</script></body></html>"""

STILL_THEN_JUMP = "(t,b)=>{b.style.left=(t>=0.5?100:0)+'px'}"           # 2 different pictures
MOVING = "(t,b)=>{b.style.left=Math.round(t*30)*4+'px'}"                  # a new picture every frame


def ffmpeg():
    from studio import settings

    return settings.ffmpeg()


@unittest.skipUnless(HAS_BROWSER, "no Edge or Chrome installed")
class Dedup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-dedup-"))

    def page(self, seek: str, body: str = "") -> dict:
        p = self.tmp / f"p{len(list(self.tmp.glob('p*.html')))}.html"
        p.write_text(PAGE % {"seek": seek, "body": body}, encoding="utf-8")
        return {"width": W, "height": H, "fps": FPS, "duration": 2.0, "visuals": str(p)}

    def frames(self, plan: dict, n: int = 30) -> tuple[int, list[bytes]]:
        """Recorder.frame() over frames 0..n-1: (screenshots taken, images)."""
        rec = br.Recorder(plan, "png", dedup=bool(plan.get("dedup", True)))
        out, taken = [], 0
        try:
            for i in range(n):
                data, reused = rec.frame(br.frame_time(i, FPS))
                taken += not reused
                out.append(data)
        finally:
            rec.close()
        return taken, out

    def test_still_page_reuses_frames(self):
        taken, imgs = self.frames(self.page(STILL_THEN_JUMP))
        self.assertEqual(taken, 2, "one screenshot before the jump at 0.5 s, one after")
        self.assertEqual(len(imgs), 30)
        self.assertEqual(len(set(imgs)), 2)
        self.assertNotEqual(imgs[14], imgs[15], "frame 15 (t = 0.5) is the new picture")

    def test_moving_page_captures_every_frame(self):
        taken, imgs = self.frames(self.page(MOVING))
        self.assertEqual(taken, 30)
        self.assertEqual(len(set(imgs)), 30)

    def test_canvas_turns_it_off(self):
        taken, _ = self.frames(self.page(STILL_THEN_JUMP, '<canvas width="10" height="10"></canvas>'))
        self.assertEqual(taken, 30, "a canvas can change without the DOM changing")

    def test_plan_can_turn_it_off(self):
        taken, _ = self.frames(dict(self.page(STILL_THEN_JUMP), dedup=False))
        self.assertEqual(taken, 30)

    def test_hidden_animation_does_not_count(self):
        # an SVG group at opacity 0 animating every frame (a scene not on screen) leaves the picture still
        body = '<svg width="10" height="10" style="position:absolute"><g id="g" style="opacity:0"><rect width="5" height="5"/></g></svg>'
        seek = "(t,b)=>{document.getElementById('g').setAttribute('transform','translate('+t*7+',0)')}"
        taken, _ = self.frames(self.page(seek, body))
        self.assertEqual(taken, 1)
        # ... but not once it shows
        visible = body.replace('style="opacity:0"', "")
        taken, _ = self.frames(self.page(seek, visible))
        self.assertEqual(taken, 30)

    def test_hidden_in_flow_element_still_counts(self):
        # opacity 0 but in the flow: its size moves what follows it, so it stays in the comparison
        body = '<div style="position:absolute;top:0"><span id="s" style="opacity:0;display:inline-block"></span><i>x</i></div>'
        seek = "(t,b)=>{document.getElementById('s').style.width=Math.round(t*30)+'px'}"
        taken, _ = self.frames(self.page(seek, body))
        self.assertEqual(taken, 30)

    def test_display_none_with_a_gradient_still_counts(self):
        # a hidden gradient still paints whatever uses it
        body = ('<svg width="100" height="100" style="position:absolute"><defs style="display:none"><linearGradient id="lg">'
                '<stop id="st" offset="0" stop-color="#f00"/></linearGradient></defs>'
                '<rect width="100" height="100" fill="url(#lg)"/></svg>')
        seek = "(t,b)=>{document.getElementById('st').setAttribute('stop-color',t<0.5?'#f00':'#00f')}"
        taken, _ = self.frames(self.page(seek, body))
        self.assertEqual(taken, 2)

    def test_reused_frame_is_what_a_capture_gives(self):
        plan = self.page(STILL_THEN_JUMP)
        rec = br.Recorder(plan, "png", dedup=True)
        try:
            for i in range(20):
                data, reused = rec.frame(br.frame_time(i, FPS))
                if reused:
                    self.assertEqual(data, rec.capture(), f"frame {i}")
        finally:
            rec.close()

    def segment(self, plan: dict, start: int, end: int) -> tuple[int, int, int, bytes]:
        from studio.render.__main__ import encoder_args

        out = self.tmp / f"seg{start}-{end}-{plan.get('dedup', True)}.mp4"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = br.segment_html(dict(plan, ffmpeg=ffmpeg()), start, end, str(out), "libx264", encoder_args)
        m = re.search(r"^@@DEDUP (\d+) (\d+)$", buf.getvalue(), re.M)
        self.assertTrue(m, buf.getvalue())
        self.assertLess(buf.getvalue().index("@@DEDUP"), buf.getvalue().rindex("@@SEG"), "@@SEG stays the last line")
        raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(out), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        return code, int(m.group(1)), int(m.group(2)), raw

    def test_segment_same_video_with_and_without(self):
        if not ffmpeg():
            self.skipTest("no FFmpeg")
        plan = self.page(STILL_THEN_JUMP)
        code, taken, total, on = self.segment(plan, 5, 35)
        self.assertEqual((code, taken, total), (0, 2, 30))
        code, taken, total, off = self.segment(dict(plan, dedup=False), 5, 35)
        self.assertEqual((code, taken, total), (0, 30, 30))
        self.assertEqual(len(on), 30 * W * H * 3, "every frame is written")
        self.assertEqual(on, off, "the decoded video is the same")

    def test_segment_errors_stay_strict(self):
        if not ffmpeg():
            self.skipTest("no FFmpeg")
        plan = self.page("(t,b)=>{b.style.left='0px';if(t>=0.5)__errors.push('broke at '+t)}")
        from studio.render.__main__ import encoder_args

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = br.segment_html(dict(plan, ffmpeg=ffmpeg()), 0, 30, str(self.tmp / "e.mp4"), "libx264", encoder_args)
        self.assertEqual(code, 1)
        self.assertIn("@@ERROR Scene page error: broke at 0.5", buf.getvalue())
        self.assertNotIn("@@DEDUP", buf.getvalue())


KIT = ROOT / "studio" / "scenes"


def kit_page(root: Path, ambient: float | None, scene: str) -> dict:
    """A kit page (template, kit, a one-scene TIMING with spoken words) drawing `scene`."""
    root.mkdir(parents=True)
    for name in ("kit.js", "kit.css", "templates.js"):
        if (KIT / name).exists():
            (root / name).write_bytes((KIT / name).read_bytes())
    (root / "index.html").write_bytes((KIT / "template.html").read_bytes())
    words = [{"text": w, "start": 0.2 + 0.4 * k, "end": 0.55 + 0.4 * k} for k, w in enumerate("ek do teen char".split())]
    timing = {"width": 480, "height": 270, "fps": FPS, "duration": 3.0, "ratio": "16:9", "title": "", "title_end": 0.0,
              "header": "Test", "handle": "", "palette": "night",
              "scenes": [{"index": 0, "heading": "A", "start": 0.0, "end": 3.0,
                          "sentences": [{"text": "ek do teen char", "start": 0.2, "end": 1.75, "words": words}]}]}
    if ambient:
        timing["ambient_fps"] = ambient
    (root / "timing.js").write_text("window.TIMING = " + json.dumps(timing) + ";\n", encoding="utf-8")
    (root / "scene.js").write_text(scene, encoding="utf-8")
    return {"width": 480, "height": 270, "fps": FPS, "duration": 3.0, "visuals": str(root / "index.html")}


PRESENTER = "K.config({ progress: false }); K.presenter({ at: 0, keep: true, enter: 'none' });\n"


@unittest.skipUnless(HAS_BROWSER, "no Edge or Chrome installed")
class KitAmbient(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-ambient-"))

    def changes(self, plan: dict, frames) -> int:
        """How many of `frames` change the page (compared with the frame before)."""
        rec = br.Recorder(plan, "png", dedup=True)
        try:
            return sum(not rec.seek(br.frame_time(i, FPS), compare=True) for i in frames)
        finally:
            rec.close()

    def test_presenter_moves_every_frame_without_ambient_fps(self):
        plan = kit_page(self.tmp / "a", None, PRESENTER)
        self.assertEqual(self.changes(plan, range(10, 70)), 60)

    def test_presenter_steps_at_ambient_fps(self):
        plan = kit_page(self.tmp / "b", 10, PRESENTER)
        n = self.changes(plan, range(10, 70))  # 2 s at 30 fps: 20 steps of 1/10 s (60 without ambient_fps)
        self.assertLessEqual(n, 2 * 10 + 1)
        self.assertGreaterEqual(n, 2 * 10 - 1, "it still moves")

    def test_seek_is_a_pure_function_of_t(self):
        plan = kit_page(self.tmp / "c", 12, PRESENTER + "K.text('hi', { at: 0.5 });\n")
        rec = br.Recorder(plan, "png")
        dom = "document.getElementById('k-stage').outerHTML"
        try:
            got = {}
            for t in (1.23, 0.1, 2.9, 0.77, 1.23, 0.77, 0.1, 2.9):
                rec.seek(t)
                got.setdefault(t, set()).add(rec.page.evaluate(dom))
            self.assertTrue(all(len(v) == 1 for v in got.values()), "same DOM for the same t in any order")
            self.assertEqual(rec.page.evaluate("[K.ambient(0.45), K.ambient(0.49), K.ambient(5 / 12), K.ambientFps]"),
                             [5 / 12, 0.5, 5 / 12, 12], "the nearest step of 1/12 s")
        finally:
            rec.close()

    def test_progress_bar_whole_pixels(self):
        plan = kit_page(self.tmp / "d", None, "")
        rec = br.Recorder(plan, "png")
        try:
            for t in (0.0, 0.37, 1.111, 2.5):
                rec.seek(t)
                w = rec.page.evaluate("document.querySelector('.k-progress').style.width")
                self.assertRegex(w, r"^\d+px$")
                self.assertEqual(int(w[:-2]), round(480 * t / 3.0))
        finally:
            rec.close()


if __name__ == "__main__":
    unittest.main()
