"""Narration for a concept video with Kokoro (hexgrad/Kokoro-82M, Apache-2.0): offline, fast on a CPU,
English (American "a", British "b"; Hindi "h" and a few other languages too). Reads scripts/<name>.json
and writes one WAV per segment to audio/<name>/, like tts.py does for Indic Parler-TTS.

    .venv\\Scripts\\python tts_kokoro.py scripts/maths-4-scope.en.json

The script's "voice" picks the speaker (af_heart, bf_emma, hf_alpha, ...); its first letter is the
language. Besides durations.json it writes cues.json: where each sentence starts, as a fraction of its
segment, so explainer.py brings each piece in on its sentence exactly instead of estimating.
Segments whose WAV already exists are kept; delete one to redo it.
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

RATE = 24000
PAUSE_S = 0.28  # silence after each sentence
SPEED = 1.0     # the default; a script's "speed" overrides it (the Chapter 4 videos use 1.2)


def main(script_path: str) -> None:
    script_path = Path(script_path)
    script = json.loads(script_path.read_text(encoding="utf-8"))
    name = script_path.stem
    out_dir = Path(__file__).parent / "audio" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    voice = script.get("voice", "af_heart")
    speed = float(script.get("speed", SPEED))
    pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")  # first run downloads the model (~330 MB)

    cues_file = out_dir / "cues.json"
    durations, cues = {}, json.loads(cues_file.read_text(encoding="utf-8")) if cues_file.exists() else {}
    for seg in script["segments"]:
        wav = out_dir / f"{seg['id']}.wav"
        if wav.exists() and seg["id"] in cues:
            durations[seg["id"]] = sf.info(str(wav)).duration
            print(f"  {seg['id']}: kept ({durations[seg['id']]:.1f}s)", flush=True)
            continue
        parts, starts, at = [], [], 0
        for sentence in seg["say"]:
            starts.append(at)
            audio = np.concatenate([r.audio.numpy() for r in pipe(sentence, voice=voice, speed=speed)])
            parts += [audio, np.zeros(int(RATE * PAUSE_S), dtype=np.float32)]
            at += len(audio) + int(RATE * PAUSE_S)
        clip = np.concatenate(parts)
        sf.write(str(wav), clip, RATE)
        durations[seg["id"]] = len(clip) / RATE
        cues[seg["id"]] = [s / len(clip) for s in starts]
        print(f"  {seg['id']}: {durations[seg['id']]:.1f}s", flush=True)

    (out_dir / "durations.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
    cues_file.write_text(json.dumps(cues, indent=2), encoding="utf-8")
    print(f"Done: {sum(durations.values()):.1f}s of narration in {out_dir}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "scripts/maths-4-scope.en.json")
