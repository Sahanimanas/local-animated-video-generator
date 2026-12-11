"""The AI-scene recorder (studio/render/browser.py): WebSocket framing, frame and segment maths, and (when Edge
or Chrome is installed) recording a tiny contract page.

    .venv-app\\Scripts\\python -m unittest tests.test_browser_render -v
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.render import browser as br  # noqa: E402
from studio.render.__main__ import BROWSER_CAP, browser_workers  # noqa: E402


def server_frame(payload: bytes, opcode: int = 0x1, fin: bool = True) -> bytes:
    """A frame as the browser sends it: unmasked."""
    head = bytearray([(0x80 if fin else 0) | opcode])
    n = len(payload)
    if n < 126:
        head.append(n)
    elif n < 65536:
        head.append(126)
        head += struct.pack(">H", n)
    else:
        head.append(127)
        head += struct.pack(">Q", n)
    return bytes(head) + payload


class Framing(unittest.TestCase):
    def roundtrip(self, n: int):
        data = os.urandom(n)
        frame = br.encode_frame(data, 0x2, mask=b"\x01\x02\x03\x04")
        fin, op, payload, used = br.decode_frame(frame)
        self.assertTrue(fin)
        self.assertEqual(op, 0x2)
        self.assertEqual(payload, data)
        self.assertEqual(used, len(frame))
        return frame

    def test_small_payload(self):
        frame = self.roundtrip(5)
        self.assertEqual(frame[1] & 0x7F, 5)
        self.assertTrue(frame[1] & 0x80, "client frames are masked")

    def test_16bit_length(self):
        frame = self.roundtrip(126)
        self.assertEqual(frame[1] & 0x7F, 126)
        self.assertEqual(struct.unpack(">H", frame[2:4])[0], 126)
        self.roundtrip(65535)

    def test_64bit_length(self):
        frame = self.roundtrip(70000)
        self.assertEqual(frame[1] & 0x7F, 127)
        self.assertEqual(struct.unpack(">Q", frame[2:10])[0], 70000)

    def test_empty_payload(self):
        self.roundtrip(0)

    def test_masking_changes_bytes(self):
        data = b"hello world" * 500
        frame = br.encode_frame(data, mask=b"\xaa\xbb\xcc\xdd")
        self.assertNotIn(data, frame)

    def test_incomplete_returns_none(self):
        frame = br.encode_frame(b"x" * 300)
        for cut in (0, 1, 3, 7, len(frame) - 1):
            self.assertIsNone(br.decode_frame(frame[:cut]))

    def test_unmasked_server_frames_and_two_in_a_row(self):
        a, b = server_frame(b'{"id":1}'), server_frame(b"y" * 70000)
        fin, op, p1, used = br.decode_frame(a + b)
        self.assertEqual(p1, b'{"id":1}')
        fin, op, p2, used2 = br.decode_frame((a + b)[used:])
        self.assertEqual(len(p2), 70000)

    def test_continuation_frames_join(self):
        class FakeSock:
            def __init__(self, data):
                self.data = data
                self.sent = b""

            def recv(self, n):
                chunk, self.data = self.data[:n], self.data[n:]
                return chunk

            def sendall(self, b):
                self.sent += b

        ws = br.WebSocket.__new__(br.WebSocket)
        ws.buf = b""
        ws.sock = FakeSock(server_frame(b"ping!", 0x9) + server_frame("नमस्".encode(), 0x1, fin=False)
                           + server_frame("ते".encode(), 0x0, fin=True))
        self.assertEqual(ws.recv_text(), "नमस्ते")
        fin, op, payload, _ = br.decode_frame(ws.sock.sent)
        self.assertEqual((op, payload), (0xA, b"ping!"), "a ping is answered with a pong")


class Maths(unittest.TestCase):
    def test_frame_times(self):
        self.assertEqual(br.frame_time(0, 30), 0.0)
        self.assertAlmostEqual(br.frame_time(45, 30), 1.5)

    def test_segments_cover_every_frame_once(self):
        for frames in (1, 89, 600, 2621):
            for workers in (1, 2, 3, 4):
                bounds = [round(frames * k / workers) for k in range(workers + 1)]
                covered = [i for a, b in zip(bounds, bounds[1:]) for i in range(a, b)]
                self.assertEqual(covered, list(range(frames)))

    def test_browser_workers(self):
        self.assertEqual(browser_workers(60), 1)
        self.assertLessEqual(browser_workers(100000), BROWSER_CAP)
        self.assertGreaterEqual(browser_workers(2600), 1)

    def test_page_for(self):
        plan = {"visuals": "a/index.html"}
        self.assertEqual(br.page_for(plan, 0.0), "a/index.html", "no pages: always visuals")
        self.assertEqual(br.page_for(plan, 99.0), "a/index.html")
        plan["pages"] = [{"index": "c1/index.html", "start": 0.0}, {"index": "c2/index.html", "start": 10.5},
                         {"index": "c3/index.html", "start": 31.2}]
        self.assertEqual(br.page_for(plan, 0.0), "c1/index.html")
        self.assertEqual(br.page_for(plan, 10.49), "c1/index.html")
        self.assertEqual(br.page_for(plan, 10.5), "c2/index.html", "a page starts at its start")
        self.assertEqual(br.page_for(plan, 31.1), "c2/index.html")
        self.assertEqual(br.page_for(plan, 500.0), "c3/index.html")
        self.assertEqual(br.page_for(plan, br.frame_time(936, 30)), "c3/index.html", "31.2 s as a frame time")
        self.assertEqual(br.page_for(dict(plan, pages=[]), 20.0), "a/index.html", "an empty list: visuals")
        self.assertEqual(br.page_for(dict(plan, pages=plan["pages"][1:]), 1.0), "a/index.html",
                         "before the first start: visuals")
        self.assertEqual([br.page_rank(plan, t) for t in (0.0, 10.5, 40.0)], [1, 2, 3])
        self.assertEqual(br.page_rank({"visuals": "x"}, 5.0), 0)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:100vw;height:100vh;overflow:hidden;background:#000}
#b{position:absolute;top:0;width:100px;height:100px;background:#fff}</style></head><body><div id="b"></div><script>
window.__errors=[];addEventListener("error",e=>__errors.push(String(e.message)));
const b=document.getElementById("b");window.__duration=2;
window.__seek=t=>{b.style.left=Math.round(t*30)*10+"px";if(t>=1.5&&location.hash.includes("record")&&window.FAIL)__errors.push("fail at "+t);
return new Promise(r=>requestAnimationFrame(()=>r()))};
window.__ready=document.fonts.ready.then(()=>__seek(0));
</script></body></html>"""


@unittest.skipUnless(any(Path(p).exists() for p in br.BROWSERS), "no Edge or Chrome installed")
class Recording(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-rec-"))
        (self.tmp / "index.html").write_text(PAGE, encoding="utf-8")
        self.plan = {"width": 320, "height": 180, "fps": 30, "duration": 2.0, "visuals": str(self.tmp / "index.html")}

    def test_stills_follow_seek(self):
        paths, errors = br.stills(self.plan, [0.0, 1.0], self.tmp / "st")
        self.assertEqual(errors, [])
        self.assertEqual(len(paths), 2)
        for p in paths:
            data = p.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            w, h = struct.unpack(">II", data[16:24])
            self.assertEqual((w, h), (320, 180))
        self.assertNotEqual(paths[0].read_bytes(), paths[1].read_bytes(), "the box moved between t=0 and t=1")

    def test_missing_page_is_reported_not_raised(self):
        plan = dict(self.plan, visuals=str(self.tmp / "missing.html"))
        paths, errors = br.stills(plan, [0.0], self.tmp / "st2")
        self.assertEqual(paths, [])
        self.assertIn("does not exist", errors[0])

    def test_segment_frame_count(self):
        from studio import settings
        from studio.render.__main__ import encoder_args

        ff = settings.ffmpeg()
        if not ff:
            self.skipTest("no FFmpeg")
        out = self.tmp / "seg.mp4"
        code = br.segment_html(dict(self.plan, ffmpeg=ff), 0, 20, str(out), "libx264", encoder_args)
        self.assertEqual(code, 0)
        probe = subprocess.run([settings.ffprobe() or "ffprobe", "-v", "error", "-count_frames", "-show_entries",
                                "stream=nb_read_frames", "-of", "csv=p=0", str(out)], capture_output=True, text=True)
        self.assertEqual(probe.stdout.strip(), "20")


KIT = ROOT / "studio" / "scenes"
CHAPTER_W, CHAPTER_H = 480, 270


def chapter_scene(color: str) -> str:
    """scene.js filling the kit's main region with one colour for the whole video."""
    return ("const m = K.layout.main;\n"
            f"K.svg(`<rect x=\"0\" y=\"0\" width=\"${{m.w}}\" height=\"${{m.h}}\" fill=\"{color}\"/>`,"
            " { box: m, at: 0, keep: true, enter: \"none\" });\n")


def make_chapters(root: Path, colors: list[str], starts: list[float], duration: float) -> dict:
    """One page per chapter (chNN/: the kit, the same full TIMING, its own scene.js) and a plan with "pages"."""
    bounds = starts + [duration]
    scenes = [{"index": k, "heading": f"Chapter {k + 1}", "start": a, "end": b,
               "sentences": [{"text": f"Chapter {k + 1}.", "start": a, "end": b,
                              "words": [{"text": "Chapter", "start": a, "end": (a + b) / 2}]}]}
              for k, (a, b) in enumerate(zip(bounds, bounds[1:]))]
    timing = {"width": CHAPTER_W, "height": CHAPTER_H, "fps": 30, "duration": duration, "ratio": "16:9",
              "title": "", "title_end": 0.0, "header": "Test", "handle": "", "palette": "night", "scenes": scenes}
    pages = []
    for k, (color, start) in enumerate(zip(colors, starts)):
        d = root / f"ch{k + 1:02d}"
        d.mkdir(parents=True)
        for name in ("kit.js", "kit.css", "templates.js"):  # templates.js: loaded by template.html when present
            if (KIT / name).exists():
                (d / name).write_bytes((KIT / name).read_bytes())
        (d / "index.html").write_bytes((KIT / "template.html").read_bytes())
        (d / "timing.js").write_text("window.TIMING = " + json.dumps(timing) + ";\n", encoding="utf-8")
        (d / "scene.js").write_text(chapter_scene(color), encoding="utf-8")
        pages.append({"index": str(d / "index.html"), "start": start})
    return {"width": CHAPTER_W, "height": CHAPTER_H, "fps": 30, "duration": duration,
            "visuals": pages[0]["index"], "pages": pages}


def colour_name(r: int, g: int, b: int) -> str:
    if r > 170 and g < 90 and b < 90:
        return "red"
    if b > 170 and r < 90 and g < 90:
        return "blue"
    return f"other({r},{g},{b})"


def png_colour(path: Path, x: int, y: int) -> str:
    from PySide6.QtGui import QImage

    img = QImage(str(path))
    c = img.pixelColor(x, y)
    return colour_name(c.red(), c.green(), c.blue())


@unittest.skipUnless(any(Path(p).exists() for p in br.BROWSERS), "no Edge or Chrome installed")
class ChapterPages(unittest.TestCase):
    """Two chapter pages (same kit and TIMING; chapter 1 draws red, chapter 2 blue) switched at 1.0 s."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-chapters-"))
        self.plan = make_chapters(self.tmp, ["#ff0000", "#0000ff"], [0.0, 1.0], 2.0)
        self.x, self.y = CHAPTER_W // 2, CHAPTER_H // 2  # inside the main region

    def test_stills_switch_pages_in_any_order(self):
        times = [1.5, 0.5, 1.0, 0.0, 1.9, 0.9]
        paths, errors = br.stills(self.plan, times, self.tmp / "st")
        self.assertEqual(errors, [])
        self.assertEqual(len(paths), len(times))
        self.assertEqual([int(p.stem.split("_")[1]) for p in paths], list(range(len(times))), "the given order")
        got = [png_colour(p, self.x, self.y) for p in paths]
        self.assertEqual(got, ["blue", "red", "blue", "red", "blue", "red"])

    def test_still_html_uses_the_page_for_t(self):
        out = self.tmp / "one.png"
        br.still_html(self.plan, 1.4, str(out))
        self.assertEqual(png_colour(out, self.x, self.y), "blue")
        br.still_html(self.plan, 0.4, str(out))
        self.assertEqual(png_colour(out, self.x, self.y), "red")

    def test_missing_chapter_page(self):
        Path(self.plan["pages"][1]["index"]).unlink()
        paths, errors = br.stills(self.plan, [0.5, 1.5], self.tmp / "st3")
        self.assertEqual(len(paths), 1, "chapter 1 still made")
        self.assertTrue(any("does not exist" in e for e in errors), errors)
        rec = br.Recorder(self.plan, "png")
        try:
            with self.assertRaises(br.PageError):
                rec.load(self.plan["pages"][1]["index"])
        finally:
            rec.close()

    def test_errors_of_the_old_page_do_not_count(self):
        ch1 = Path(self.plan["pages"][0]["index"]).parent
        (ch1 / "scene.js").write_text(chapter_scene("#ff0000") + "setTimeout(() => { throw new Error('late'); }, 0);\n",
                                      encoding="utf-8")
        rec = br.Recorder(self.plan, "png", strict=False)
        try:
            rec.seek(0.2)
            rec.errors.clear()  # whatever chapter 1 reported is chapter 1's
            rec.page.events.append({"method": "Runtime.exceptionThrown",
                                    "params": {"exceptionDetails": {"text": "stale event from chapter 1"}}})
            rec.load(self.plan["pages"][1]["index"])
            rec.seek(1.5)
            self.assertEqual(rec.errors, [])
            self.assertEqual(rec._browser_errors(), [])
        finally:
            rec.close()

    def test_errors_name_the_chapter(self):
        ch2 = Path(self.plan["pages"][1]["index"]).parent
        (ch2 / "scene.js").write_text("K.nope();\n", encoding="utf-8")
        paths, errors = br.stills(self.plan, [0.5, 1.5], self.tmp / "st4")
        self.assertTrue(errors and all(e.startswith("ch02: ") for e in errors), errors)

    def test_segment_across_the_boundary(self):
        from studio import settings
        from studio.render.__main__ import encoder_args

        ff = settings.ffmpeg()
        if not ff:
            self.skipTest("no FFmpeg")
        out = self.tmp / "seg.mp4"
        code = br.segment_html(dict(self.plan, ffmpeg=ff), 20, 40, str(out), "libx264", encoder_args)
        self.assertEqual(code, 0)
        raw = subprocess.run([ff, "-v", "error", "-i", str(out), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        size = CHAPTER_W * CHAPTER_H * 3
        self.assertEqual(len(raw), 20 * size)
        got = []
        for f in range(20):
            o = f * size + (self.y * CHAPTER_W + self.x) * 3
            got.append(colour_name(raw[o], raw[o + 1], raw[o + 2]))
        self.assertEqual(got, ["red"] * 10 + ["blue"] * 10, "frames 20-29 from chapter 1, 30-39 from chapter 2")


if __name__ == "__main__":
    unittest.main()
