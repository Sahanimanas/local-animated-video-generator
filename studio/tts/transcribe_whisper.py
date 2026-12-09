"""Transcribe a lecture's audio with faster-whisper. Runs on the speech engine's venv (it has faster_whisper):

    <speech_engine>/venv/Scripts/python.exe studio/tts/transcribe_whisper.py <audio> <out.txt> [language|auto]

Model "small", CPU, int8, voice-activity filter. Prints "@@INFO <duration_s> <language> <probability>" once, then
"@@SEG <end_s>" after each segment (so the caller can show "12 of 58 min"), and "@@DONE <chars>" at the end.
The text is written to out.txt, one paragraph per pause of 1.5 s or more.
"""
import sys


def main(audio: str, out: str, language: str = "hi") -> int:
    from faster_whisper import WhisperModel

    model = WhisperModel("small", device="cpu", compute_type="int8")
    lang = None if language in ("", "auto") else language
    segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=1,
                                      condition_on_previous_text=False)
    print(f"@@INFO {info.duration:.1f} {info.language} {info.language_probability:.2f}", flush=True)
    paras, cur, last_end = [], [], 0.0
    for seg in segments:
        text = seg.text.strip()
        if text:
            if cur and seg.start - last_end >= 1.5:
                paras.append(" ".join(cur))
                cur = []
            cur.append(text)
            last_end = seg.end
        print(f"@@SEG {seg.end:.1f}", flush=True)
    if cur:
        paras.append(" ".join(cur))
    body = "\n\n".join(paras)
    with open(out, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"@@DONE {len(body)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "hi"))
