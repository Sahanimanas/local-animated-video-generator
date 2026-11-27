"""Say one sentence with a Kokoro voice, to try a voice before narrating a whole video.

    python runner/preview_voice.py <voice> <speed> <out.wav>     (the sentence comes on stdin, UTF-8)

The pipeline is built the way engine/tts_kokoro.py builds it: lang_code is the voice's first letter.
"""
import sys
from pathlib import Path


def main(voice: str, speed: float, out: str, text: str) -> int:
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    text = text.strip()
    if not text:
        raise SystemExit("Nothing to say: the sentence is empty")
    print(f"Loading Kokoro for {voice}...", flush=True)
    pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
    audio = np.concatenate([r.audio.numpy() for r in pipe(text, voice=voice, speed=speed)])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, audio, 24000)
    print(f"LAVG-PREVIEW {len(audio) / 24000:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: preview_voice.py <voice> <speed> <out.wav>  (sentence on stdin)")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.stdin.read()))
