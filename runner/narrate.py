"""Narrate a project with the engine's Kokoro narrator (engine/tts_kokoro.py), unchanged.

    python runner/narrate.py C:\\path\\to\\project

tts_kokoro.main() writes to <its own folder>/audio/<script stem>/ at its own SPEED. This points both
at the project: the module's __file__ at the project folder (so the WAVs land in
<project>/audio/script/) and SPEED at the script's "speed". Before it runs, WAVs made from other
words or another voice are deleted (app/core/narration.py), so exactly those segments are redone.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT / "engine"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core import narration  # noqa: E402
from app.core.voices import DEFAULT_SPEED  # noqa: E402


def main(folder: str) -> int:
    proj = Path(folder).resolve()
    script_path = proj / "script.json"
    script = json.loads(script_path.read_text(encoding="utf-8"))
    audio = proj / "audio" / "script"
    audio.mkdir(parents=True, exist_ok=True)

    redo = narration.drop_stale(script, audio)
    todo = [sid for sid, st in narration.status(script, audio).items() if st != "ok"]
    print(f"LAVG-TOTAL {len(script['segments'])} {len(todo)}", flush=True)
    if redo:
        print(f"Re-narrating (words or voice changed): {', '.join(redo)}", flush=True)
    print(f"Voice {script.get('voice', 'af_heart')}, speed {script.get('speed', DEFAULT_SPEED)}", flush=True)
    narration.plan(script, audio)

    print("Loading Kokoro...", flush=True)
    import tts_kokoro  # imports torch and kokoro: a few seconds

    tts_kokoro.SPEED = float(script.get("speed", DEFAULT_SPEED))
    tts_kokoro.__file__ = str(proj / "_narration.py")  # main(): Path(__file__).parent / "audio" / "script"
    tts_kokoro.main(str(script_path))
    print("LAVG-NARRATED", flush=True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: narrate.py <project folder>")
    sys.exit(main(sys.argv[1]))
