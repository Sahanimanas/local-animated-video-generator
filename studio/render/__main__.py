"""The frame renderer, run as its own process so a job can be cancelled by ending its process tree:

    <app python> -m studio.render plan.json                       the whole video
    <app python> -m studio.render plan.json --png out.png [--preview SECONDS]   one still
    <app python> -m studio.render plan.json --stills OUT_DIR T1,T2,...          stills (AI scene pages)

A plan with "visuals" (an AI scene page, studio/scenes/CONTRACT.md) is recorded in headless Edge/Chrome
(studio/render/browser.py) instead of being painted with QPainter; everything else is the same. A long video may
also have "pages" (one page per chapter, "visuals" = the first): every segment, still and --png picks the page
for its time itself (browser.page_for), so nothing here depends on how many pages there are.

Painting a frame is single-threaded CPU work (QPainter), so the video is cut into `workers` frame ranges, each
painted by its own process on its own core and encoded to a video-only segment (NVENC on the NVIDIA GPU when
plan["encoder"] is h264_nvenc, else x264); the segments are then joined without re-encoding and the narration
added in one quick pass (see AUDIO_ARGS for the AAC settings that avoid an FFmpeg 9.1 encoder stall).

Prints "@@PROGRESS <frame> <frames>" as it goes and "@@DONE <seconds> <frames>" at the end; if NVENC fails,
the segments are redone with x264 ("@@NOTE ...").
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


# FFmpeg 9.1's native AAC encoder with its default "twoloop" coder can loop forever on some narrations at
# 192 kb/s (seen on an Indic Parler-TTS take); the "fast" coder at 160 kb/s does not (mono speech: plenty).
AUDIO_ARGS = ["-c:a", "aac", "-aac_coder", "fast", "-b:a", "160k", "-ar", "48000"]


def encoder_args(encoder: str) -> list[str]:
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "21", "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]


def auto_workers(frames: int, encoder: str) -> int:
    """Processes painting in parallel. Each needs ~1 core to paint; x264 also wants cores to encode, NVENC does
    not. Short videos are not worth the start-up (~1 s per process)."""
    cores = os.cpu_count() or 4
    if frames < 240:
        return 1
    # measured on the 5600H (12 threads), 1173 frames at 1080x1920: NVENC 18.5 s with 1 painter, 10.5 s with 4
    # (6: no better); x264 18.8 s with 1, 13.6 s with 3 (4 or more: no better, the encoders take the cores)
    cap = min(4, max(1, cores // 3)) if encoder == "h264_nvenc" else min(3, max(1, cores // 4))
    return max(1, min(cap, frames // 150))


def browser_workers(frames: int) -> int:
    """Headless browsers recording in parallel (each browser itself uses several threads)."""
    cores = os.cpu_count() or 4
    if frames < 120:
        return 1
    # measured on the 5600H (12 threads), 600 frames at 1920x1080 (headless Edge, JPEG screenshots ~60 ms each,
    # NVENC): 1 browser 41.4 s (14.5 fps), 2: 23.4 s, 3: 17.3 s, 4: 14.2 s (42 fps), 5: 13.9 s, 6: 15.0 s
    return max(1, min(BROWSER_CAP, max(1, cores // 3), frames // 90))


BROWSER_CAP = 4  # 5 is no faster than 4 and 6 is slower; Edge's GPU mode (--use-angle=d3d11) was 0.8 fps


def paint(style, img, t: float) -> None:
    from PySide6.QtGui import QPainter

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    style.paint(p, t)
    p.end()


def still(plan: dict, t: float, out: str) -> None:
    from PySide6.QtGui import QImage

    from .styles import STYLES

    style = STYLES[plan["style"]](plan)
    img = QImage(plan["width"], plan["height"], QImage.Format_ARGB32_Premultiplied)
    paint(style, img, t)
    img.save(out)


# ---------------------------------------------------------------------- one segment (a child process)
def segment(plan: dict, start: int, end: int, out: str, encoder: str) -> int:
    if plan.get("visuals"):
        from .browser import segment_html

        return segment_html(plan, start, end, out, encoder, encoder_args)
    from PySide6.QtGui import QImage

    from .styles import STYLES

    W, H, fps = plan["width"], plan["height"], plan["fps"]
    style = STYLES[plan["style"]](plan)
    cmd = [plan["ffmpeg"], "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", "-an", *encoder_args(encoder), "-pix_fmt", "yuv420p", out]
    with open(out + ".log", "w", encoding="utf-8") as log:
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log, creationflags=_NO_WINDOW)
        img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
        try:
            for i in range(start, end):
                paint(style, img, i / fps)
                ff.stdin.write(img.constBits().tobytes())
                if (i - start) % 10 == 9:
                    print(f"@@SEG {i - start + 1}", flush=True)
            ff.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        code = ff.wait()
    print(f"@@SEG {end - start}", flush=True)
    return 0 if code == 0 and Path(out).exists() else 1


# ---------------------------------------------------------------------- the whole video (the parent)
def _run_segments(plan_path: str, plan: dict, encoder: str, workers: int, frames: int, work: Path) -> list[Path] | None:
    bounds = [round(frames * k / workers) for k in range(workers + 1)]
    done = [0] * workers
    lock = threading.Lock()
    errors: list[str] = []
    procs, outs = [], []
    for k in range(workers):
        out = work / f"seg{k:02d}.mp4"
        outs.append(out)
        cmd = [sys.executable, "-m", "studio.render", plan_path, "--segment", str(bounds[k]), str(bounds[k + 1]),
               str(out), encoder]
        procs.append(subprocess.Popen(cmd, cwd=str(Path(__file__).resolve().parents[2]), stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, creationflags=_NO_WINDOW))

    def read(k: int, proc: subprocess.Popen) -> None:
        last = 0.0
        for line in proc.stdout:
            if line.startswith("@@ERROR"):
                with lock:
                    errors.append(line.strip()[8:])
                if line.startswith(("@@ERROR Scene page", "@@ERROR Recording")):
                    for other in procs:  # the page is broken: the other ranges would fail too, stop them now
                        if other is not proc and other.poll() is None:
                            subprocess.run(["taskkill", "/F", "/T", "/PID", str(other.pid)], capture_output=True,
                                           creationflags=_NO_WINDOW)
                continue
            if line.startswith("@@SEG "):
                with lock:
                    done[k] = int(line.split()[1])
                    total = sum(done)
                now = time.time()
                if now - last > 0.25 or total == frames:
                    last = now
                    print(f"@@PROGRESS {total} {frames}", flush=True)

    threads = [threading.Thread(target=read, args=(k, p), daemon=True) for k, p in enumerate(procs)]
    for t in threads:
        t.start()
    codes = [p.wait() for p in procs]
    for t in threads:
        t.join(timeout=5)
    _run_segments.errors = errors  # type: ignore[attr-defined]
    return outs if all(c == 0 for c in codes) and all(o.exists() for o in outs) else None


def render(plan_path: str, plan: dict) -> int:
    frames = frame_count(plan)
    encoder = plan.get("encoder", "libx264")
    html = bool(plan.get("visuals"))
    workers = int(plan.get("workers") or (browser_workers(frames) if html else auto_workers(frames, encoder)))
    out = Path(plan["output"])
    work = out.with_name("_segments")
    work.mkdir(exist_ok=True)
    t0 = time.time()
    print(f"@@NOTE {workers} {'browser recorder' if html else 'painter'}(s), encoder {encoder}", flush=True)
    segs = _run_segments(plan_path, plan, encoder, workers, frames, work)
    page_errors = [e for e in getattr(_run_segments, "errors", []) if e.startswith(("Scene page", "Recording"))]
    if segs is None and page_errors:  # the page itself is broken: another encoder will not help
        print(f"@@ERROR {page_errors[0]}", flush=True)
        return 1
    if segs is None and encoder != "libx264":
        print("@@NOTE NVENC failed; redoing the frames with x264 on the CPU", flush=True)
        encoder = "libx264"
        segs = _run_segments(plan_path, plan, encoder, auto_workers(frames, encoder), frames, work)
    if segs is None:
        logs = "\n".join(p.read_text(encoding="utf-8", errors="replace")[-300:] for p in work.glob("*.log"))
        print(f"@@ERROR Encoding failed. {logs.strip()[-600:]}", flush=True)
        return 1
    err = join(plan, segs, frames)
    if err:
        print(f"@@ERROR {err}", flush=True)
        return 1
    print(f"@@DONE {time.time() - t0:.2f} {frames} {workers} {encoder}", flush=True)
    return 0


def frame_count(plan: dict) -> int:
    return math.ceil(plan["duration"] * plan["fps"])


def join(plan: dict, segs: list[Path], frames: int) -> str:
    """Join the video-only segments (in order, no re-encoding), add the narration, write plan["output"] and remove
    the segments' folder. Returns "" or what went wrong."""
    out = Path(plan["output"])
    work = segs[0].parent if segs else out.with_name("_segments")
    listing = work / "segments.txt"
    listing.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
    tmp = out.with_name(out.stem + ".part.mp4")
    cmd = [plan["ffmpeg"], "-nostdin", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
           "-i", plan["audio"], "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", *AUDIO_ARGS,
           "-t", f"{frames / plan['fps']:.3f}", "-movflags", "+faststart", str(tmp)]
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=_NO_WINDOW,
                           timeout=max(60.0, plan["duration"] * 2))
    except subprocess.TimeoutExpired:
        return "Adding the narration to the video took too long (FFmpeg stalled)."
    if r.returncode != 0 or not tmp.exists():
        return f"Joining the video failed (exit {r.returncode}): {r.stderr.strip()[-500:]}"
    tmp.replace(out)
    for f in work.iterdir():
        f.unlink(missing_ok=True)
    work.rmdir()
    return ""


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    plan = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    if "--segment" in argv and plan.get("visuals"):
        i = argv.index("--segment")
        return segment(plan, int(argv[i + 1]), int(argv[i + 2]), argv[i + 3], argv[i + 4])
    if "--segment" in argv:
        from PySide6.QtGui import QGuiApplication

        i = argv.index("--segment")
        app = QGuiApplication(["studio-render"])  # the Windows platform plugin: the system fonts, no window
        code = segment(plan, int(argv[i + 1]), int(argv[i + 2]), argv[i + 3], argv[i + 4])
        del app
        return code
    if "--stills" in argv:
        from .browser import stills

        i = argv.index("--stills")
        times = [float(x) for x in argv[i + 2].split(",") if x.strip()]
        layout: dict = {}
        try:
            paths, errors = stills(plan, times, Path(argv[i + 1]), layout)
        except RuntimeError as e:  # no browser, or it would not start
            print(f"@@ERRORS {json.dumps([str(e)], ensure_ascii=False)}", flush=True)
            return 2
        for p in paths:  # still_<k>_<t>.png
            print(f"@@STILL {p} {p.stem.split('_')[-1]}", flush=True)
        print(f"@@LAYOUT {json.dumps(layout, ensure_ascii=False)}", flush=True)
        print(f"@@ERRORS {json.dumps(errors, ensure_ascii=False)}", flush=True)
        return 0
    if "--png" in argv and plan.get("visuals"):
        from .browser import still_html

        t = float(argv[argv.index("--preview") + 1]) if "--preview" in argv else 1.0
        still_html(plan, t, argv[argv.index("--png") + 1])
        return 0
    if "--png" in argv:
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication(["studio-render"])
        t = float(argv[argv.index("--preview") + 1]) if "--preview" in argv else 1.0
        still(plan, t, argv[argv.index("--png") + 1])
        del app
        return 0
    return render(argv[0], plan)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
