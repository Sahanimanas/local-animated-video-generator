"""The frame renderer, run as its own process so a job can be cancelled by ending it:

    <app python> -m studio.render plan.json [--preview SECONDS --png out.png]

Paints every frame with the plan's style and pipes it to FFmpeg with the narration. Prints
"@@PROGRESS <frame> <frames>" as it goes and "@@DONE <seconds>" at the end. --png renders one still instead
(used by the tests and for the style thumbnails).
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QImage, QPainter

from .styles import STYLES

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def encoder_args(encoder: str) -> list[str]:
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "21", "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]


def paint(style, img: QImage, t: float) -> None:
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    style.paint(p, t)
    p.end()


def still(plan: dict, t: float, out: str) -> None:
    style = STYLES[plan["style"]](plan)
    img = QImage(plan["width"], plan["height"], QImage.Format_ARGB32_Premultiplied)
    paint(style, img, t)
    img.save(out)


def render(plan: dict) -> int:
    W, H, fps = plan["width"], plan["height"], plan["fps"]
    frames = math.ceil(plan["duration"] * fps)
    style = STYLES[plan["style"]](plan)
    out = Path(plan["output"])
    tmp = out.with_name(out.stem + ".part.mp4")
    cmd = [plan["ffmpeg"], "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", plan["audio"], *encoder_args(plan.get("encoder", "libx264")),
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-shortest", str(tmp)]
    log = open(plan["log"], "a", encoding="utf-8")
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log, creationflags=_NO_WINDOW)
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    t0 = time.time()
    step = max(1, fps // 3)
    try:
        for i in range(frames):
            paint(style, img, i / fps)
            ff.stdin.write(img.constBits().tobytes())
            if i % step == 0 or i == frames - 1:
                print(f"@@PROGRESS {i + 1} {frames}", flush=True)
        ff.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    code = ff.wait()
    log.close()
    if code != 0 or not tmp.exists():
        print(f"@@ERROR FFmpeg failed (exit {code}); see {plan['log']}", flush=True)
        return 1
    tmp.replace(out)
    print(f"@@DONE {time.time() - t0:.2f} {frames}", flush=True)
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    plan = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    app = QGuiApplication(["studio-render"])  # the Windows platform plugin: the system fonts, no window shown
    if "--png" in argv:
        t = float(argv[argv.index("--preview") + 1]) if "--preview" in argv else 1.0
        still(plan, t, argv[argv.index("--png") + 1])
        return 0
    code = render(plan)
    del app
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
