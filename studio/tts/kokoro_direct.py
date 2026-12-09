"""Kokoro straight from the engine Python (manim + kokoro + torch), for voices the speech engine does not carry
(the English ones). Runs as a separate process:

    <engine python> studio/tts/kokoro_direct.py job.json

job.json: {"voice": "af_heart", "speed": 1.0, "scenes": [{"id": "s01", "say": "...", "out": "C:/.../s01.wav"}]}
Prints "@@SCENE <id> <seconds>" after each scene, so the window can show progress.
"""
import json
import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline

RATE = 24000


def main(path: str) -> None:
    job = json.loads(open(path, encoding="utf-8").read())
    voice, speed = job["voice"], float(job.get("speed", 1.0))
    print("@@LOADING", flush=True)
    pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
    print("@@READY", flush=True)
    for scene in job["scenes"]:
        chunks = [r.audio.numpy() for r in pipe(scene["say"], voice=voice, speed=speed)]
        audio = np.concatenate(chunks) if chunks else np.zeros(RATE // 2, dtype=np.float32)
        sf.write(scene["out"], audio, RATE, subtype="PCM_16")
        print(f"@@SCENE {scene['id']} {len(audio) / RATE:.2f}", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
