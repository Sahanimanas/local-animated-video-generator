"""Which segments already have narration that matches the script.

engine/tts_kokoro.py keeps every segment whose WAV exists, whatever the voice or words were. The app
records what each WAV was made from (voice, speed, sentences) in a manifest beside it, so changing a
sentence or the voice re-narrates exactly the segments it affects. Used by the GUI (status) and by
runner/narrate.py (deleting stale WAVs before the engine runs).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .voices import DEFAULT_SPEED, DEFAULT_VOICE

MANIFEST = "app-manifest.json"


def segment_hash(seg: dict, voice: str, speed: float) -> str:
    key = json.dumps({"voice": voice, "speed": round(float(speed), 3), "say": seg.get("say", [])},
                     ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def script_voice(script: dict) -> tuple[str, float]:
    return script.get("voice", DEFAULT_VOICE), float(script.get("speed", DEFAULT_SPEED))


def load_manifest(audio_dir: Path) -> dict:
    f = Path(audio_dir) / MANIFEST
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_manifest(audio_dir: Path, manifest: dict) -> None:
    (Path(audio_dir) / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def status(script: dict, audio_dir: Path) -> dict[str, str]:
    """segment id -> "ok" (narrated, matches), "stale" (narrated from other words or another voice) or "missing"."""
    audio_dir = Path(audio_dir)
    voice, speed = script_voice(script)
    manifest = load_manifest(audio_dir)
    cues = {}
    try:
        cues = json.loads((audio_dir / "cues.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    out = {}
    for seg in script.get("segments", []):
        sid = seg.get("id", "")
        wav = audio_dir / f"{sid}.wav"
        if not wav.exists() or sid not in cues:
            out[sid] = "missing"
        elif manifest.get(sid) != segment_hash(seg, voice, speed):
            out[sid] = "stale"
        else:
            out[sid] = "ok"
    return out


def drop_stale(script: dict, audio_dir: Path) -> list[str]:
    """Delete WAVs that no longer match the script, so the engine makes them again. Returns their ids."""
    audio_dir = Path(audio_dir)
    gone = []
    for sid, st in status(script, audio_dir).items():
        if st == "stale":
            (audio_dir / f"{sid}.wav").unlink(missing_ok=True)
            gone.append(sid)
    cues_file = audio_dir / "cues.json"
    if gone and cues_file.exists():  # their old sentence starts must not outlive them
        try:
            cues = json.loads(cues_file.read_text(encoding="utf-8"))
            cues_file.write_text(json.dumps({k: v for k, v in cues.items() if k not in gone}, indent=2), encoding="utf-8")
        except (OSError, ValueError):
            cues_file.unlink(missing_ok=True)
    return gone


def plan(script: dict, audio_dir: Path) -> None:
    """Record, before the engine runs, what every segment's WAV will be made from. The engine only keeps
    a WAV that is also in its cues.json, which it writes at the very end, so a run stopped halfway
    leaves no segment marked "ok" that was not finished."""
    voice, speed = script_voice(script)
    manifest = load_manifest(audio_dir)
    for seg in script.get("segments", []):
        manifest[seg["id"]] = segment_hash(seg, voice, speed)
    save_manifest(audio_dir, manifest)
