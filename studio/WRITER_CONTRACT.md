# Script Writer: the contract (UI tab "Write script" <-> server <-> studio/sources.py, studio/writer.py)

Turns source material (YouTube lectures, web pages, PDFs, text, pasted transcripts) into a Video Studio plain
script (`# title`, `## heading`, blank line = scene), cleaned of classroom talk and tuned for the chosen voice.

## Sources: `studio/sources.py`

```python
Source = {"kind": "youtube" | "url" | "file" | "text", "value": str}   # value: link, path or the text itself
fetch(source, work_dir: Path, on_log, register) -> dict
#   {"kind", "value", "title", "text", "method", "chars", "language", "path"?}
#   method: "subtitles:hi" | "subtitles:en" | "auto-subtitles:hi" | "whisper" | "html" | "file" | "pdf" | "pasted"
#   PDFs: text extracted if possible without new dependencies; otherwise "text" is "" and "path" is set, and the
#   writer lets Claude read the PDF itself (Claude Code's Read tool reads PDFs).
#   Raises SourceError(message) with a clear, user-facing message.
prefilter(text) -> (kept_text, removed: list[{"text", "reason"}])
#   deterministic first pass: greetings, attendance, "can you hear me", like/subscribe/bell/comment, chat/doubts
#   housekeeping, "chalo shuru karte hain", timestamps, [Music]/[Applause] tags, repeated filler; Hinglish in
#   Roman and Devanagari and English. Conservative: when unsure keep the line (Claude does the careful pass).
```

YouTube: yt-dlp (installed in .venv-app) for subtitles (manual first, then auto-generated; Hindi, then English,
then any), json3 or vtt parsed to plain text with duplicates from rolling auto-captions removed. No subtitles:
audio only (bestaudio, m4a/webm) + faster-whisper from the speech engine venv
(`<speech_engine_dir>/venv/Scripts/python.exe`), model "small", CPU int8, language auto (hi preferred),
progress lines. Long lectures are fine (1-3 h).

## Writer job: `studio/writer.py`

Request (POST /api/write):

```js
{ sources: [{kind, value}], topic: "Limits and Derivatives", audience: "Class 11 students",
  language: "hinglish",          // hinglish | hindi | english
  english_words: "devanagari",   // devanagari (best for Indian voices: Parler, Indic-TTS, Kokoro hi) | roman (Sarvam, English voices)
  engine: "sarvam",              // the voice it is tuned for: sarvam | kokoro | parler | indictts
  style: "educational",          // educational | reel | documentary | storytelling | conversational
  duration_s: 240, extra: "free text instructions", keep_examples: true }
```

Stages (for the stepper and ETA): `sources` -> `clean` -> `write` -> `tune` -> `done`.

Job snapshot (GET /api/write/<id>):

```js
{ id, status: "queued"|"running"|"done"|"failed"|"cancelled", detail, error, log: [..],
  eta: { elapsed, remaining, finish_at, overall, stages: [{key, label, state, fraction, seconds}] },
  result: { script, title, chars, estimated_seconds,
            removed: [{text, reason}],          // classroom talk and off-topic lines taken out (prefilter + Claude)
            notes: [..],                         // what was simplified, dropped, or should be checked
            lint: [{level: "error"|"warn"|"info", code, msg, scene, sentence}],  // pronunciation report
            sources: [{kind, value, title, method, chars}] } }
```

Other endpoints:
- `POST /api/write/<id>/cancel` -> `{ok}`
- `POST /api/write/lint {script, language, english_words, engine}` -> `{lint, chars, estimated_seconds, scenes}`
- `POST /api/write/save {script, name}` -> `{path}` (saved to `<output_dir>/scripts/<name>.txt`)
- `GET /api/scripts` -> `{items: [{name, path, modified, chars}]}`; `POST /api/scripts/read {path}` -> `{script}`
- `POST /api/pick-file {title, kind: "pdf"|"text"|"any"}` -> `{path|null}` (window mode only)
- `GET /api/writer/state` -> `{styles: [{id, name, hint}], languages: [...], engines_tuning: {engine: note},
   ytdlp: bool, whisper: bool, claude_ok: bool}`
