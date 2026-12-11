"""The local HTTP server behind the window: the web UI (studio/web/) and a small JSON API. Standard library only,
bound to 127.0.0.1, so nothing is reachable from the network.

    GET  /api/state            settings, engines and voices, ratios, styles, palettes, fonts, defaults
    POST /api/settings         save settings (partial)            POST /api/sarvam/test   check a key
    POST /api/estimate         time estimate for a form           POST /api/voice-preview a short sample
    POST /api/jobs             start a job                         GET  /api/jobs[/<id>]   status, ETA
    POST /api/jobs/<id>/cancel                                     GET  /api/library       finished videos
    POST /api/open             open a video / show it in Explorer  POST /api/pick-folder   folder dialog
    GET  /media/<id>/thumb.jpg, /media/<id>/video, /media/preview/<file>.wav
"""
from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import jobs as jb
from . import settings, ttslint, visuals, voices
from . import writer as wr
from .render import RATIOS, size_for
from .render.palettes import PALETTES
from .tts import local, sarvam

WEB = Path(__file__).resolve().parent / "web"
PREVIEWS = settings.HOME / "previews"
VERSION = "1.0"
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

STYLES = [
    {"id": "kinetic", "name": "Kinetic captions",
     "description": "Big bold words pop in as they are spoken, the current word on a colour pill, over a drifting colour background."},
    {"id": "slides", "name": "Explainer slides",
     "description": "A slide per scene: its heading, then each sentence as a numbered card that slides in when it is spoken."},
    {"id": "minimal", "name": "Minimal karaoke",
     "description": "One sentence at a time, centred, lit word by word on a calm gradient."},
]

SAMPLES = {
    "hi": "नमस्ते! ये मेरी आवाज़ का एक छोटा सा sample है। आज हम कुछ नया सीखेंगे।",
    "en": "Hello! This is a short sample of my voice. Today we will learn something new.",
}


class State:
    manager: jb.Manager | None = None
    picker = None  # set by the window: picker(title) -> str | None (runs a Qt folder dialog)
    file_picker = None  # set by the window: file_picker(title, kind) -> str | None (a Qt file dialog)
    writer: wr.WriterManager | None = None
    windowed = False
    _nvenc: bool | None = None
    _ids: dict[str, str] = {}  # job id -> folder, for /media
    remote: dict | None = None  # a form sent by `python -m studio.send`, for the open window to run


def _nvenc() -> bool:
    return settings.nvenc_ok()


def public_settings(data: dict) -> dict:
    key = settings.sarvam_key(data)
    return {"output_dir": data["output_dir"], "speech_engine_dir": data["speech_engine_dir"],
            "ffmpeg": data.get("ffmpeg", ""), "encoder": data.get("encoder") or "auto",
            "theme": data.get("theme", "system"), "sarvam_key_set": bool(key),
            "claude": data.get("claude", ""), "claude_model": data.get("claude_model", ""),
            "claude_parallel": settings.claude_parallel(data),
            "template_minutes": settings.template_minutes(data), "sarvam_parallel": settings.sarvam_parallel(data),
            "sarvam_key_masked": settings.masked(key), "last": data.get("last") or {}}


def app_state() -> dict:
    data = settings.load()
    return {
        "settings": public_settings(data),
        "engines": voices.catalogue(data["speech_engine_dir"], settings.engine_python()),
        "ratios": list(RATIOS),
        "sizes": {r: {str(q): list(size_for(r, q)) for q in (720, 1080)} for r in RATIOS},
        "styles": STYLES,
        "palettes": [{"id": k, "name": v["name"], "dark": v["dark"], "bg": v["bg"], "bg2": v["bg2"],
                      "blobs": v["blobs"], "accent": v["accent"], "text": v["text"]} for k, v in PALETTES.items()],
        "fonts": jb.FONTS,
        "form_defaults": jb.FORM_DEFAULTS,
        "ffmpeg_ok": bool(settings.ffmpeg(data)),
        "claude_ok": bool(visuals.claude_exe(data)),
        "nvenc": _nvenc(),
        "windowed": State.windowed,
        "version": VERSION,
    }


def job_snapshot(job: jb.Job) -> dict:
    snap = job.snapshot()
    State._ids[job.id] = str(job.dir)
    if job.status == "done" and (job.dir / "thumb.jpg").exists():
        snap["thumb_url"] = f"/media/{job.id}/thumb.jpg"
    return snap


def library() -> list[dict]:
    items = jb.library(Path(settings.load()["output_dir"]))
    for it in items:
        State._ids[it["id"]] = it["folder"]
        it["thumb_url"] = f"/media/{it['id']}/thumb.jpg" if it["thumb"] else ""
        it["video_url"] = f"/media/{it['id']}/video"
    return items


def voice_preview(body: dict) -> str:
    form = jb.clean_form({**body, "script": "x"})
    lang = "en" if (form["engine"] == "sarvam" and form["language"] == "en-IN") or \
                   (form["engine"] == "kokoro" and form["voice"][:1] in "ab") or \
                   (form["engine"] == "indictts" and form["voice"] in ("male", "female")) else "hi"
    text = (body.get("text") or SAMPLES[lang]).strip()[:300]
    key = jb.voice_key(form, "preview\x1f" + text)
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    out = PREVIEWS / f"{key}.wav"
    if out.exists():
        return f"/media/preview/{out.name}"
    data = settings.load()
    if form["engine"] == "sarvam":
        sarvam.synth(text, out, key=settings.sarvam_key(data), model=form["model"], speaker=form["voice"],
                     language=form["language"], pace=form["pace"])
    else:
        work = Path(tempfile.mkdtemp(prefix="preview-", dir=str(PREVIEWS)))
        kw = dict(on_scene=lambda *_: None, on_log=lambda *_: None, register=lambda *_: None, log=work / "log.txt")
        scenes = [{"id": "p01", "say": text}]
        if form["engine"] == "kokoro" and not form["voice"].startswith("h"):
            local.kokoro_direct(scenes, work, voice=form["voice"], pace=form["pace"],
                                engine_python=settings.engine_python(), **kw)
        else:
            local.speech_engine(scenes, work, engine=form["engine"], voice=form["voice"], pace=form["pace"],
                                se_dir=Path(data["speech_engine_dir"]), **kw)
        (work / "p01.wav").replace(out)
    return f"/media/preview/{out.name}"


def sarvam_test(key: str) -> dict:
    key = (key or settings.sarvam_key()).strip()
    if not key:
        return {"ok": False, "message": "No key entered."}
    tmp = Path(tempfile.gettempdir()) / f"sarvam-test-{os.getpid()}.wav"
    try:
        sarvam.synth("Hello.", tmp, key=key, model="bulbul:v3", speaker="shubh", language="en-IN", retries=0,
                     timeout=30)
        return {"ok": True, "message": "The key works: Sarvam answered with audio."}
    except sarvam.SarvamError as e:
        return {"ok": False, "message": str(e)}
    finally:
        tmp.unlink(missing_ok=True)


def open_path(path: str, reveal: bool) -> None:
    p = Path(path)
    if not p.exists():
        raise ValueError("That file is no longer there.")
    if reveal:
        if p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            os.startfile(str(p))  # type: ignore[attr-defined]
    else:
        os.startfile(str(p))  # type: ignore[attr-defined]


class Handler(BaseHTTPRequestHandler):
    server_version = "VideoStudio/" + VERSION

    def log_message(self, fmt, *args):  # quiet: the window has no console
        pass

    # ------------------------------------------------------------------ plumbing
    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def _file(self, path: Path, ctype: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            self._json({"error": "not found"}, 404)
            return
        ctype = ctype or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        size = path.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = int(b) if a and b else size - 1
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    # ------------------------------------------------------------------ routes
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                return self._file(WEB / "index.html", "text/html; charset=utf-8")
            if path.startswith("/static/"):
                target = (WEB / path[len("/static/"):]).resolve()
                if WEB.resolve() not in target.parents:
                    return self._json({"error": "not found"}, 404)
                ctype = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                         ".svg": "image/svg+xml"}.get(target.suffix)
                return self._file(target, ctype)
            if path == "/api/state":
                return self._json(app_state())
            if path == "/api/jobs":
                return self._json({"jobs": [job_snapshot(State.manager.jobs[i]) for i in reversed(State.manager.order)]})
            if path.startswith("/api/jobs/"):
                job = State.manager.jobs.get(path.split("/")[3])
                return self._json(job_snapshot(job)) if job else self._json({"error": "No such job."}, 404)
            if path == "/api/library":
                return self._json({"items": library()})
            if path == "/api/writer/state":
                return self._json(wr.writer_state())
            if path.startswith("/api/write/"):
                job = State.writer.jobs.get(path.split("/")[3])
                return self._json(job.snapshot()) if job else self._json({"error": "No such writer job."}, 404)
            if path == "/api/scripts":
                return self._json({"items": wr.saved_scripts()})
            if path == "/api/remote":  # the window asks: was a script (or a writer brief) sent to me? (taken once)
                sent, State.remote = State.remote, None
                if sent and "write" in sent:
                    return self._json({"form": None, "write": sent["write"]})
                return self._json({"form": sent})
            if path.startswith("/media/preview/"):
                name = Path(path).name
                return self._file(PREVIEWS / name, "audio/wav")
            if path.startswith("/media/"):
                parts = path.split("/")
                if len(parts) >= 4:
                    folder = State._ids.get(parts[2])
                    if folder is None:
                        library()
                        folder = State._ids.get(parts[2])
                    if folder:
                        if parts[3] == "thumb.jpg":
                            return self._file(Path(folder) / "thumb.jpg", "image/jpeg")
                        if parts[3] == "video":
                            vids = sorted(p for p in Path(folder).glob("*.mp4") if not p.name.endswith(".part.mp4"))
                            if vids:
                                return self._file(vids[0], "video/mp4")
            return self._json({"error": "not found"}, 404)
        except Exception as e:  # keep the server alive whatever happens in one request
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        body = self._body()
        try:
            if path == "/api/settings":
                changes = {k: v for k, v in body.items() if k in settings.DEFAULTS}
                if "encoder" in changes and changes["encoder"] not in ("auto", "libx264", "h264_nvenc"):
                    changes.pop("encoder")
                if "theme" in changes and changes["theme"] not in ("system", "light", "dark"):
                    changes.pop("theme")
                return self._json({"settings": public_settings(settings.save(changes))})
            if path == "/api/sarvam/test":
                return self._json(sarvam_test(str(body.get("key") or "")))
            if path == "/api/estimate":
                return self._json(State.manager.estimate(body))
            if path == "/api/jobs":
                job = State.manager.submit(body)
                return self._json({"job": job_snapshot(job)})
            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                return self._json({"ok": State.manager.cancel(path.split("/")[3])})
            if path == "/api/open":
                open_path(str(body.get("path") or ""), bool(body.get("reveal")))
                return self._json({"ok": True})
            if path == "/api/write":
                return self._json({"job": State.writer.submit(body).snapshot()})
            if path.startswith("/api/write/") and path.endswith("/cancel"):
                return self._json({"ok": State.writer.cancel(path.split("/")[3])})
            if path == "/api/write/lint":
                req = wr.clean_request({**body, "sources": [{"kind": "text", "value": "x"}], "topic": "x"})
                text = str(body.get("script") or "")
                return self._json({"lint": ttslint.lint(text, req["language"], req["english_words"], req["engine"]),
                                   **ttslint.summary(text, req["engine"])})
            if path == "/api/write/save":
                text = str(body.get("script") or "")
                if not text.strip():
                    raise ValueError("The script is empty.")
                return self._json({"path": wr.save_script(text, str(body.get("name") or "script"))})
            if path == "/api/scripts/read":
                return self._json({"script": wr.read_script(str(body.get("path") or ""))})
            if path == "/api/pick-file":
                if not State.file_picker:
                    return self._json({"path": None})
                return self._json({"path": State.file_picker(str(body.get("title") or "Choose a file"),
                                                             str(body.get("kind") or "any"))})
            if path == "/api/pick-folder":
                if not State.picker:
                    return self._json({"path": None})
                return self._json({"path": State.picker(str(body.get("title") or "Choose a folder"))})
            if path == "/api/remote" and isinstance(body.get("write"), dict):  # studio.send --write
                brief = wr.clean_request(body["write"])
                if not brief["sources"] or not brief["topic"]:
                    raise ValueError("A writer request needs at least one source and a topic.")
                State.remote = {"write": brief}
                return self._json({"ok": True})
            if path == "/api/remote":  # python -m studio.send: hand a script to the open window
                form = jb.clean_form(body)
                if not form["script"].strip():
                    raise ValueError("The script is empty.")
                State.remote = form
                return self._json({"ok": True})
            if path == "/api/voice-preview":
                return self._json({"url": voice_preview(body)})
            return self._json({"error": "not found"}, 404)
        except (ValueError, sarvam.SarvamError, local.LocalVoiceError) as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)


def start(port: int = 0) -> ThreadingHTTPServer:
    """Start the server on a thread; port 0 picks a free one. Returns the server (server.server_port)."""
    if State.manager is None:
        State.manager = jb.Manager()
    if State.writer is None:
        State.writer = wr.WriterManager()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True, name="http").start()
    return srv
