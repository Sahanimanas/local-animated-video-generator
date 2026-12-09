"""Script Writer: source material in, a Video Studio plain script out, cleaned and tuned for the chosen voice.

    sources (YouTube / web page / file / pasted, studio/sources.py)
      -> clean   (sources.prefilter: greetings, attendance, mic checks, like/subscribe ...)
      -> write   (Claude Code on this PC, `claude -p`: turns the cleaned material into narration for the ear,
                  drops the remaining classroom talk and lists what it removed, keeps facts and worked examples)
      -> tune    (studio/ttslint.py: digits, symbols, Roman text, long sentences, nukta ...; Claude fixes the
                  errors, at most two rounds)

Contract with the UI and the server: studio/WRITER_CONTRACT.md. The narration rules extend the reel pipeline's
writer (insta reel/_pipeline/speech_engine/se/writer.py): no invented facts, Hindi only in Devanagari, written for
the ear, no stock openers.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import eta, settings, ttslint, visuals
from . import script as sp

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

STAGES = ("sources", "clean", "write", "tune", "done")
LABELS = {"sources": "Fetch sources", "clean": "Clean", "write": "Write", "tune": "Tune", "done": "Done"}

STYLES = [
    {"id": "educational", "name": "Educational", "hint": "A clear teacher: one idea per sentence, step by step, "
     "worked examples, a short recap at the end.",
     "rule": "Clear teacher voice. One idea per sentence, build step by step, repeat the key point once, end with a "
             "one-scene recap."},
    {"id": "reel", "name": "Reel", "hint": "A hook first, very short sentences, one takeaway, a call to action.",
     "rule": "Hook in the first sentence, very short sentences, fast pace, one clear takeaway, a short call to "
             "action at the end. Energetic but not shouting."},
    {"id": "documentary", "name": "Documentary", "hint": "Calm and descriptive, for history, places and "
     "inventions.", "rule": "Calm, authoritative, descriptive. Slightly longer sentences, vivid but factual "
     "wording; describe places and buildings so they can be shown; no slang."},
    {"id": "storytelling", "name": "Storytelling", "hint": "A warm narrator with scenes and small suspense; never "
     "invents events.", "rule": "Warm narrator. Scene-setting, a little suspense, natural pauses between beats. "
     "Never invent events or details."},
    {"id": "conversational", "name": "Conversational", "hint": "A friendly senior explaining, with light "
     "questions.", "rule": "Like a friendly senior explaining to a younger friend. Direct address (आप), light "
     "questions, everyday words."},
]
LANGUAGES = [{"id": "hinglish", "name": "Hinglish"}, {"id": "hindi", "name": "Hindi"},
             {"id": "english", "name": "English"}]

WRITE_EST = {"fixed": 75.0, "per_kchar": 2.5}   # Claude writing: seconds + seconds per 1,000 source characters


def _tts_rules(language: str, english_words: str, engine: str) -> str:
    if language == "english":
        return """Language: clear Indian English for narration.
- Maths and symbols in words as spoken: "x squared minus four, over x minus two", "the limit as x tends to two",
  "f dash x", "d y by d x", "n times x to the power n minus one". No symbols, brackets or formulas in the text.
- Numbers: years and counts as digits are fine; inside maths, words."""
    hindi = "Write in Hindi (Devanagari), common spoken Hindi, not Sanskritised; use an English term only where " \
            "Indian teachers normally say it in English." if language == "hindi" else \
            "Write natural Hinglish exactly as an Indian teacher speaks: Hindi grammar and words, everyday English " \
            "words and technical terms where they are normally said in English."
    if english_words == "devanagari":
        script_rule = """- EVERY word in Devanagari, including English words, written the way they are said: लिमिट, डेरिवेटिव,
  स्लोप, टैंजेंट, फ़ंक्शन, पॉलिनोमियल. Abbreviations letter by letter: एन सी ई आर टी, एच सी एफ, डी एन ए.
  Names as said: न्यूटन, शाहजहाँ. No Latin letters anywhere in the spoken text.
- Nukta for English f and z sounds: फ़ंक्शन, ज़ीरो, फ़ॉर्मूला, फ़ैक्टर, रिज़ल्ट."""
    else:
        script_rule = """- Hindi words in Devanagari ONLY (never Roman Hindi). English words and technical terms may stay in Roman
  letters as normally written (limit, derivative, slope). Abbreviations as said (N C E R T, HCF is fine)."""
    numbers = """- NO digits. Numbers as words the way a teacher says them: in maths, English number words (टू, थ्री,
  ट्वेंटी फ़ाइव, हंड्रेड); for years and amounts, Hindi (सन् अठारह सौ सत्तावन, तीन सौ साल)."""
    if english_words == "roman":
        numbers = numbers.replace("टू, थ्री,\n  ट्वेंटी फ़ाइव, हंड्रेड", "two, three, twenty five (or टू, थ्री)")
    return f"""Language: {hindi}
{script_rule}
{numbers}
- NO symbols or formulas: spell maths as spoken — बटा (over), इन्टू (times), प्लस, माइनस, बराबर, की पावर,
  स्क्वेयर, क्यूब, रूट, टेंड्स टू (→), एफ़ ऑफ़ एक्स, एफ़ डैश एक्स, डी वाई बाय डी एक्स, पाई, थीटा, इन्फ़िनिटी,
  ग्रेटर दैन, लेस दैन. Variables as letters: एक्स, वाई, ए, बी, एन, एच.
- Voice notes for {engine}: {ttslint.ENGINE_NOTES.get(engine, '')}"""


def _prompt(req: dict, sources: list[dict], cleaned: list[str]) -> str:
    style = next((s for s in STYLES if s["id"] == req["style"]), STYLES[0])
    cps = ttslint.CPS.get(req["engine"], 14.0)
    target = int(req["duration_s"] * cps)
    parts = []
    for k, (src, text) in enumerate(zip(sources, cleaned), 1):
        head = f"SOURCE {k}: {src.get('title') or src['value']} ({src['kind']}, {src.get('method', '')})"
        if text.strip():
            parts.append(f"{head}\n\"\"\"\n{text.strip()}\n\"\"\"")
        elif src.get("path"):
            parts.append(f"{head}\nRead this file yourself with the Read tool: {Path(src['path']).as_posix()}")
    extra = req.get("extra", "").strip()
    return f"""You write narration for an educational video that a text-to-speech voice will read. Turn the SOURCES into a
Video Studio script about: {req['topic']}
Audience: {req['audience']}. Style ({style['name']}): {style['rule']}
Target length: about {target} spoken characters (about {int(req['duration_s'])} seconds); stay within 15%.
{"Keep the worked examples from the sources (re-check every calculation)." if req.get("keep_examples", True) else "Explain the ideas; skip long worked examples."}
{("Extra instructions from the user: " + extra) if extra else ""}

The sources may be a teacher's lecture transcript. Take ONLY the subject matter. Remove everything else, for example:
greetings and small talk ("hello bacho, kya haal chal hai"), attendance and waiting ("kya sab aa gaye hain, chalo
class shuru karte hain"), mic/screen checks, chat and doubt housekeeping, like/share/subscribe and channel promos,
reprimands, breaks, personal stories unrelated to the topic, repeated "theek hai? samjhe?", and repetitions caused
by speaking. Auto-captions have recognition errors: fix obvious ones from context.

Content rules:
1. Preserve the facts and meaning of the sources. NEVER add facts, numbers, dates, names or quotations that are not
   in the sources. If the sources are thin, write less rather than inventing. Re-check all maths you keep.
2. Order the material so it teaches well: motivation, idea, example, rule, recap.
3. Write for the ear: short natural sentences (mostly under 20 words), one idea each.
4. Avoid stock openers and filler ("दोस्तों", "इस वीडियो में हम", "आइए जानते हैं", "Welcome to").
5. Pauses: a comma wherever a teacher would breathe, especially before an answer ("जवाब है, टू एक्स"); a full stop
   ends each idea; "?" for questions. No ellipses, dashes, quotes, brackets, emoji or markdown in spoken text.

Speech rules (this is what makes the voice sound natural):
{_tts_rules(req['language'], req['english_words'], req['engine'])}

Format of script.txt (exactly this):
# <Title in Roman letters>

## <Short scene heading in Roman Hinglish/English: shown on screen, not spoken>
<the spoken text of the scene: 1 to 6 sentences, under {ttslint.SCENE_LIMIT.get(req['engine'], 900)} characters>

## <next heading>
...

Use the Write tool to create two files in the current folder:
- script.txt: the script above.
- writer.json: {{"title": "...", "removed": [{{"text": "<a line you dropped, short>", "reason": "greeting|attendance|
  audio-check|promo|housekeeping|off-topic|repetition|filler"}}], "notes": ["<what you simplified, dropped or the
  user should check, e.g. an unclear auto-caption>"]}} (removed: up to 40 representative lines).
Then reply with one line: DONE.

{chr(10).join(parts)}
"""


def _fix_prompt(script: str, issues: list[dict], req: dict) -> str:
    lines = "\n".join(f"- scene {i['scene']}, sentence {i['sentence']}: {i['msg']} [{i['excerpt']}]"
                      for i in issues[:40])
    return f"""script.txt (in the current folder) is a narration script for a text-to-speech voice. A pronunciation
check found these problems:
{lines}

Speech rules:
{_tts_rules(req['language'], req['english_words'], req['engine'])}

Fix ONLY the sentences with problems (Edit or Write script.txt), keeping the meaning, the facts, the headings and
the format. Then reply with one line: DONE."""


class WriterJob:
    def __init__(self, req: dict):
        self.id = uuid.uuid4().hex[:10]
        self.req = req
        self.status, self.detail, self.error = "queued", "Waiting", ""
        self.log = collections.deque(maxlen=300)
        self.live: eta.Live | None = None
        self.result: dict | None = None
        self.proc: subprocess.Popen | None = None
        self.cancel_requested = False
        self.created = time.time()
        self.dir = settings.HOME / "writer" / f"{time.strftime('%Y%m%d-%H%M%S')}-{self.id}"

    def say(self, text: str) -> None:
        self.detail = text
        self.log.append(f"{time.strftime('%H:%M:%S')}  {text}")

    def snapshot(self) -> dict:
        snap = {"id": self.id, "status": self.status, "detail": self.detail, "error": self.error,
                "log": list(self.log)[-80:], "result": self.result, "created": self.created}
        if self.live and self.status == "running":
            snap["eta"] = self.live.snapshot()
        elif self.live:
            snap["eta"] = {"elapsed": round(time.time() - self.live.started, 1), "remaining": 0}
        return snap

    def check(self) -> None:
        if self.cancel_requested:
            raise visuals.VisualsError("cancelled")


def clean_request(body: dict) -> dict:
    req = {
        "sources": [s for s in (body.get("sources") or []) if isinstance(s, dict) and str(s.get("value", "")).strip()
                    and s.get("kind") in ("youtube", "url", "file", "text")][:12],
        "topic": str(body.get("topic") or "").strip()[:200],
        "audience": str(body.get("audience") or "Class 11 students").strip()[:120],
        "language": body.get("language") if body.get("language") in ("hinglish", "hindi", "english") else "hinglish",
        "engine": body.get("engine") if body.get("engine") in ttslint.CPS else "sarvam",
        "style": body.get("style") if any(s["id"] == body.get("style") for s in STYLES) else "educational",
        "duration_s": max(30.0, min(1800.0, float(body.get("duration_s") or 240))),
        "extra": str(body.get("extra") or "")[:2000],
        "keep_examples": bool(body.get("keep_examples", True)),
    }
    ew = body.get("english_words")
    req["english_words"] = ew if ew in ("devanagari", "roman") else ttslint.suggested_english_words(req["engine"],
                                                                                                    req["language"])
    if req["language"] == "english":
        req["english_words"] = "roman"
    return req


class WriterManager:
    def __init__(self):
        self.jobs: dict[str, WriterJob] = {}
        self.lock = threading.Lock()  # one Claude writer at a time

    def submit(self, body: dict) -> WriterJob:
        req = clean_request(body)
        if not req["sources"]:
            raise ValueError("Add at least one source: a YouTube link, a web page, a file or pasted text.")
        if not req["topic"]:
            raise ValueError("Write the topic or chapter the script is about.")
        if not visuals.claude_exe():
            raise ValueError("The Script Writer needs Claude Code (the claude CLI) on this PC.")
        job = WriterJob(req)
        self.jobs[job.id] = job
        threading.Thread(target=self._run, args=(job,), daemon=True, name=f"writer-{job.id}").start()
        return job

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job.status not in ("queued", "running"):
            return False
        job.cancel_requested = True
        if job.proc and job.proc.poll() is None:
            from .jobs import _kill_tree
            _kill_tree(job.proc)
        return True

    # ------------------------------------------------------------------ the job
    def _run(self, job: WriterJob) -> None:
        with self.lock:
            if job.cancel_requested:
                job.status = "cancelled"
                return
            job.status = "running"
            job.dir.mkdir(parents=True, exist_ok=True)
            n_src = len(job.req["sources"])
            job.live = eta.Live({"sources": 6.0 * n_src, "clean": 1.0, "write": WRITE_EST["fixed"], "tune": 20.0,
                                 "done": 0.5}, order=STAGES, labels=LABELS)
            try:
                self._work(job)
                job.status = "done"
                job.say("Your script is ready")
            except visuals.VisualsError as e:
                job.status = "cancelled" if job.cancel_requested else "failed"
                job.error = "" if job.cancel_requested else str(e)
                job.say("Cancelled" if job.cancel_requested else f"Stopped: {e}")
            except Exception as e:  # noqa: BLE001
                if job.cancel_requested:
                    job.status, job.detail = "cancelled", "Cancelled"
                else:
                    job.status, job.error = "failed", f"{type(e).__name__}: {e}"
                    job.say(f"Stopped: {e}")
                    (job.dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")

    def _work(self, job: WriterJob) -> None:
        from . import sources as srcmod

        req = job.req

        def register(proc):
            job.proc = proc
            if job.cancel_requested:
                from .jobs import _kill_tree
                _kill_tree(proc)

        # 1. sources
        fetched = []
        for k, s in enumerate(req["sources"]):
            job.check()
            job.say(f"Reading source {k + 1} of {len(req['sources'])}: {s['kind']}")
            try:
                got = srcmod.fetch(s, job.dir / f"source{k + 1:02d}", job.say, register)
            except srcmod.SourceError as e:
                raise visuals.VisualsError(f"Source {k + 1} ({s['value'][:60]}): {e}") from None
            fetched.append(got)
            job.live.progress((k + 1) / len(req["sources"]))
        total_chars = sum(len(f.get("text") or "") for f in fetched)
        job.live.set_estimate("write", WRITE_EST["fixed"] + WRITE_EST["per_kchar"] * total_chars / 1000)

        # 2. clean
        job.live.enter("clean")
        cleaned, removed = [], []
        for f in fetched:
            kept, gone = srcmod.prefilter(f.get("text") or "")
            cleaned.append(kept)
            removed += gone
        job.say(f"Removed {len(removed)} lines of classroom talk before writing")
        for k, text in enumerate(cleaned):
            (job.dir / f"source{k + 1:02d}.clean.txt").write_text(text, encoding="utf-8")

        # 3. write
        job.live.enter("write")
        job.say("Claude is writing the script")
        t0 = time.time()
        add_dirs = sorted({str(Path(f["path"]).parent) for f in fetched if f.get("path") and not (f.get("text") or "").strip()})
        self._claude(job, _prompt(req, fetched, cleaned), add_dirs, register)
        script_file = job.dir / "script.txt"
        if not script_file.exists():
            raise visuals.VisualsError("Claude did not write script.txt.")
        meta = {}
        try:
            meta = json.loads((job.dir / "writer.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        WRITE_EST["fixed"] = round(0.6 * WRITE_EST["fixed"] + 0.4 * (time.time() - t0), 1)

        # 4. tune
        job.live.enter("tune")
        for round_ in range(2):
            job.check()
            text = script_file.read_text(encoding="utf-8")
            issues = [i for i in ttslint.lint(text, req["language"], req["english_words"], req["engine"])
                      if i["level"] == "error"]
            if not issues:
                break
            job.say(f"Fixing {len(issues)} pronunciation problems (round {round_ + 1})")
            self._claude(job, _fix_prompt(text, issues, req), [], register, tools="Read,Edit,Write")
            job.live.progress(0.5 * (round_ + 1))
        text = script_file.read_text(encoding="utf-8").strip() + "\n"
        lint = ttslint.lint(text, req["language"], req["english_words"], req["engine"])
        summ = ttslint.summary(text, req["engine"])
        job.live.enter("done")
        job.result = {
            "script": text, "title": meta.get("title") or sp.parse(text).title or req["topic"],
            "chars": summ["chars"], "estimated_seconds": summ["estimated_seconds"], "scenes": summ["scenes"],
            "removed": (removed + [r for r in meta.get("removed", []) if isinstance(r, dict)])[:120],
            "notes": [str(n) for n in meta.get("notes", [])][:40],
            "lint": lint,
            "sources": [{"kind": f["kind"], "value": f["value"], "title": f.get("title", ""),
                         "method": f.get("method", ""), "chars": f.get("chars", len(f.get("text") or ""))}
                        for f in fetched],
            "request": req,
        }
        (job.dir / "result.json").write_text(json.dumps(job.result, ensure_ascii=False, indent=1), encoding="utf-8")

    def _claude(self, job: WriterJob, prompt: str, add_dirs: list[str], register, tools: str = "Read,Write") -> None:
        data = settings.load()
        exe = visuals.claude_exe(data)
        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
               "--strict-mcp-config", "--permission-mode", "dontAsk", "--tools", tools,
               "--allowedTools", *tools.split(",")]
        for d in add_dirs:
            cmd += ["--add-dir", d]
        if (data.get("claude_model") or "").strip():
            cmd += ["--model", data["claude_model"].strip()]
        env = {**os.environ, "PYTHONUTF8": "1"}
        if data.get("claude_config_dir"):
            env["CLAUDE_CONFIG_DIR"] = data["claude_config_dir"]
        with open(job.dir / "claude.log", "a", encoding="utf-8") as lf:
            proc = subprocess.Popen(cmd, cwd=str(job.dir), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                    creationflags=_NO_WINDOW)
            register(proc)
            proc.stdin.write(prompt)
            proc.stdin.close()
            result = {}
            for line in proc.stdout:
                lf.write(line)
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "assistant":
                    for part in ev.get("message", {}).get("content", []):
                        if part.get("type") == "tool_use":
                            name = part.get("name")
                            target = Path(str((part.get("input") or {}).get("file_path", ""))).name
                            if name == "Read":
                                job.say(f"Claude is reading {target}")
                            elif name in ("Write", "Edit"):
                                job.say(f"Claude is writing {target}")
                elif ev.get("type") == "result":
                    result = ev
            code = proc.wait()
        job.check()
        if code != 0 and not result:
            raise visuals.VisualsError(f"Claude stopped (exit {code}); see {job.dir / 'claude.log'}")
        if result.get("is_error"):
            raise visuals.VisualsError("Claude reported an error: " + str(result.get("result", ""))[:300])


def writer_state() -> dict:
    import importlib.util

    data = settings.load()
    se_py = Path(data["speech_engine_dir"]) / "venv" / "Scripts" / "python.exe"
    return {"styles": [{k: s[k] for k in ("id", "name", "hint")} for s in STYLES], "languages": LANGUAGES,
            "engines_tuning": ttslint.ENGINE_NOTES, "ytdlp": importlib.util.find_spec("yt_dlp") is not None,
            "whisper": se_py.exists(), "claude_ok": bool(visuals.claude_exe(data))}


def saved_scripts(limit: int = 60) -> list[dict]:
    folder = Path(settings.load()["output_dir"]) / "scripts"
    if not folder.exists():
        return []
    items = sorted(folder.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [{"name": p.stem, "path": str(p), "modified": p.stat().st_mtime, "chars": p.stat().st_size} for p in items]


def save_script(text: str, name: str) -> str:
    folder = Path(settings.load()["output_dir"]) / "scripts"
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w\- ]+", "", name, flags=re.UNICODE).strip().replace(" ", "-")[:60] or sp.slug(name)
    path = folder / f"{stem}.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


def read_script(path: str) -> str:
    p = Path(path)
    folder = (Path(settings.load()["output_dir"]) / "scripts").resolve()
    if folder not in p.resolve().parents:
        raise ValueError("Only scripts in the scripts folder can be opened here.")
    return p.read_text(encoding="utf-8")
