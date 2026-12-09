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


if __name__ == "__main__":
    unittest.main()
