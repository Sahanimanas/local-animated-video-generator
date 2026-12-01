"""FFmpeg: every clip into one shape, stills into motion, the narration track, the final video.

Every intermediate clip is H.264 yuv420p at the build's size and frame rate with no audio, and exactly
as many frames as the timeline gives its job, so the final pass is a plain concatenation. The command
builders are pure functions (tested without FFmpeg); run() executes one.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
INTERMEDIATE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-an"]
FINAL = {"preview": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26"],
         "720p": ["-c:v", "libx264", "-preset", "medium", "-crf", "19"],
         "1080p": ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]}
TOLERANCE = 3   # frames a Manim span may be off by before it counts as a timing fault (padded or cut)


class FFmpegError(RuntimeError):
    pass


def run(cmd: list[str], log=print) -> None:
    log("> " + " ".join(f'"{c}"' if " " in str(c) else str(c) for c in cmd))
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-15:])
        raise FFmpegError(f"ffmpeg failed ({p.returncode}):\n{tail}")


def probe_frames(ffprobe: str, path: Path) -> tuple[int, float]:
    """(video frames, seconds) of a file, counted by decoding (exact, a second or two per clip)."""
    p = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
                        "-show_entries", "stream=nb_read_frames:format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise FFmpegError(f"ffprobe could not read {path}: {p.stderr.strip()[-300:]}")
    d = json.loads(p.stdout)
    return int(d["streams"][0]["nb_read_frames"]), float(d["format"]["duration"])


def fit_filter(w: int, h: int) -> str:
    """Scale into w x h keeping the aspect ratio, letterboxed on black."""
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"


def conform_cmd(ff: str, src: Path, dst: Path, w: int, h: int, fps: int, frames: int, have: int | None = None) -> list[str]:
    """A rendered clip (Manim, or any file) to the build's shape and exactly `frames` frames:
    resampled to fps, cut if long, the last frame held if short."""
    vf = [fit_filter(w, h), f"fps={fps}"]
    if have is not None and have < frames:
        vf.append(f"tpad=stop_mode=clone:stop={frames - have}")
    elif have is None:
        vf.append(f"tpad=stop_mode=clone:stop={frames}")   # unknown length: pad generously, -frames:v cuts
    return [ff, "-y", "-v", "error", "-i", str(src), "-vf", ",".join(vf), "-frames:v", str(frames), *INTERMEDIATE, str(dst)]


def frames_cmd(ff: str, pattern: str, dst: Path, w: int, h: int, fps: int, frames: int) -> list[str]:
    """A numbered PNG sequence (Blender's frame_%04d.png, starting at 1) to a clip."""
    return [ff, "-y", "-v", "error", "-framerate", str(fps), "-start_number", "1", "-i", pattern,
            "-vf", fit_filter(w, h), "-frames:v", str(frames), *INTERMEDIATE, str(dst)]


MOTIONS = ("push_in", "pull_out", "pan_left", "pan_right", "pan_up", "pan_down", "still")


def kenburns_filter(w: int, h: int, fps: int, frames: int, motion: str = "push_in", zoom: float = 1.15) -> str:
    """A slow camera move over a still. The image is first scaled up 4x so zoompan's whole-pixel
    steps do not show as jitter."""
    n = max(frames - 1, 1)
    big_w, big_h = w * 4, h * 4
    pre = f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},setsar=1"
    z_in, z_out = f"1+({zoom}-1)*on/{n}", f"{zoom}-({zoom}-1)*on/{n}"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    slide_x, slide_y = f"(iw-iw/zoom)*on/{n}", f"(ih-ih/zoom)*on/{n}"
    z, x, y = {
        "push_in": (z_in, cx, cy),
        "pull_out": (z_out, cx, cy),
        "pan_right": (str(zoom), slide_x, cy),
        "pan_left": (str(zoom), f"(iw-iw/zoom)-{slide_x}", cy),
        "pan_down": (str(zoom), cx, slide_y),
        "pan_up": (str(zoom), cx, f"(ih-ih/zoom)-{slide_y}"),
        "still": ("1", "0", "0"),
    }[motion]
    return f"{pre},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},setsar=1"


def kenburns_cmd(ff: str, image: Path, dst: Path, w: int, h: int, fps: int, frames: int, motion: str = "push_in",
                 zoom: float = 1.15) -> list[str]:
    return [ff, "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-i", str(image),
            "-vf", kenburns_filter(w, h, fps, frames, motion, zoom), "-frames:v", str(frames), *INTERMEDIATE, str(dst)]


def concat_list(clips: list[Path], path: Path) -> Path:
    path.write_text("".join(f"file '{Path(c).as_posix()}'\n" for c in clips), encoding="utf-8")
    return path


def final_cmd(ff: str, concat: Path, audio: Path, dst: Path, quality: str, subtitles: Path | None = None) -> list[str]:
    cmd = [ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(audio)]
    if subtitles is not None:
        cmd += ["-i", str(subtitles)]
    cmd += ["-map", "0:v", "-map", "1:a"]
    if subtitles is not None:
        cmd += ["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"]
    cmd += [*FINAL[quality], "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)]
    return cmd


# ---------------------------------------------------------------------------- narration track
def narration_track(timeline: dict, audio_dir: Path, dst: Path, rate: int = 24000) -> float:
    """One WAV for the whole video: each segment's narration placed at its first frame (after any
    "hold"), silence to the segment's last frame. Sample-exact against the frame timeline, so sound and
    picture cannot drift apart. Returns the length in seconds. Needs numpy and soundfile."""
    import numpy as np
    import soundfile as sf

    fps = timeline["fps"]
    total = round(timeline["frames"] * rate / fps)
    out = np.zeros(total, dtype=np.float32)
    for seg in timeline["segments"]:
        wav = Path(audio_dir) / f"{seg['id']}.wav"
        if not wav.exists():
            continue
        data, sr = sf.read(str(wav), dtype="float32")
        data = data if data.ndim == 1 else data.mean(axis=1)
        if sr != rate:
            raise ValueError(f"{wav.name} is {sr} Hz; the narration track is {rate} Hz")
        a = round((seg["start"] + seg["narration_start"]) * rate / fps)
        b = round(seg["end"] * rate / fps)
        piece = data[: max(0, b - a)]
        out[a:a + len(piece)] = piece
    dst.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dst), out, rate)
    return total / rate


# ---------------------------------------------------------------------------- subtitles
def _stamp(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(script: dict, timeline: dict) -> str:
    """One subtitle per spoken sentence (what is said, from "say"), from where it starts to where the
    next one starts."""
    fps = timeline["fps"]
    tl = {s["id"]: s for s in timeline["segments"]}
    lines, n = [], 0
    for seg in script["segments"]:
        t = tl.get(seg["id"])
        if not t:
            continue
        starts = [t["start"] + c for c in t["cues"]]
        ends = starts[1:] + [t["start"] + t["narration_end"]]
        for sentence, a, b in zip(seg["say"], starts, ends):
            n += 1
            lines.append(f"{n}\n{_stamp(a / fps)} --> {_stamp(max(b, a + 1) / fps)}\n{sentence.strip()}\n")
    return "\n".join(lines)
