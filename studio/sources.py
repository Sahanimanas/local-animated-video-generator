"""Source material for the Script Writer: YouTube lectures, web pages, files and pasted text -> plain text.

    fetch({"kind": "youtube"|"url"|"file"|"text", "value": ...}, work_dir, on_log, register) -> dict
        {"kind", "value", "title", "text", "method", "chars", "language", "path"?}
    prefilter(text) -> (kept_text, [{"text", "reason"}])   classroom / YouTube chatter, deterministic and cautious

YouTube: yt-dlp (in .venv-app) as a child process, subtitles first (manual, then auto-generated; Hindi, English,
then any), json3 or vtt parsed to text. No subtitles: the audio only, transcribed by faster-whisper on the speech
engine's venv (studio/tts/transcribe_whisper.py). Web pages: urllib + html.parser, keeping headings, paragraphs,
lists and tables, dropping navigation and link lists. PDFs: simple text streams are read with the standard
library; when that gives little (custom fonts, Devanagari), "text" is "" and "path" is set so Claude reads the
PDF itself. The contract is studio/WRITER_CONTRACT.md.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

from . import settings

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")
WHISPER_SCRIPT = Path(__file__).resolve().parent / "tts" / "transcribe_whisper.py"


class SourceError(RuntimeError):
    pass


def _noop(*_a, **_k):
    return None


def _language(text: str, hint: str = "") -> str:
    if hint:
        return hint.split("-")[0].lower()
    letters = re.findall(r"[A-Za-zऀ-ॿ]", text[:20000])
    if not letters:
        return ""
    dev = sum(1 for c in letters if "ऀ" <= c <= "ॿ")
    return "hi" if dev / len(letters) > 0.3 else "en"


def _result(source: dict, title: str, text: str, method: str, language: str = "", path: str = "") -> dict:
    text = text.strip()
    out = {"kind": source["kind"], "value": source["value"], "title": title.strip(), "text": text,
           "method": method, "chars": len(text), "language": _language(text, language)}
    if path:
        out["path"] = path
    return out


# ---------------------------------------------------------------------- dispatcher
def fetch(source: dict, work_dir: Path, on_log: Callable[[str], None] = _noop,
          register: Callable[[subprocess.Popen], None] = _noop) -> dict:
    kind, value = source.get("kind"), (source.get("value") or "").strip()
    if not value:
        raise SourceError("A source is empty.")
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    if kind == "youtube" or (kind == "url" and is_youtube(value)):
        return fetch_youtube({"kind": "youtube", "value": value}, work_dir, on_log, register)
    if kind == "url":
        return fetch_url({"kind": "url", "value": value}, on_log)
    if kind == "file":
        return fetch_file({"kind": "file", "value": value}, on_log)
    if kind == "text":
        return _result(source, "", value, "pasted")
    raise SourceError(f"Unknown source kind: {kind}")


# ---------------------------------------------------------------------- YouTube
_YT_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be")


def is_youtube(url: str) -> bool:
    try:
        return urllib.parse.urlparse(url if "://" in url else "https://" + url).hostname in _YT_HOSTS
    except ValueError:
        return False


def youtube_id(url: str) -> str:
    """The video id of a watch / youtu.be / shorts / embed / live link (timestamps ignored). Raises SourceError
    for a playlist-only link."""
    u = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    q = urllib.parse.parse_qs(u.query)
    vid = ""
    if u.hostname and u.hostname.endswith("youtu.be"):
        vid = u.path.strip("/").split("/")[0]
    elif q.get("v"):
        vid = q["v"][0]
    else:
        m = re.match(r"^/(?:shorts|embed|live|v)/([^/?#]+)", u.path)
        if m:
            vid = m.group(1)
    if not vid:
        if q.get("list") or u.path.startswith("/playlist"):
            raise SourceError("That is a playlist link. Add the videos one by one (each lecture's own link).")
        raise SourceError("That does not look like a YouTube video link.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
        raise SourceError("That YouTube link has an unexpected video id.")
    return vid


def _ytdlp(args: list[str], register, timeout: float = 600) -> subprocess.CompletedProcess:
    cmd = [settings.app_python(), "-m", "yt_dlp", "--no-playlist", "--no-warnings", "--ignore-config", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            errors="replace", creationflags=_NO_WINDOW)
    register(proc)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise SourceError("YouTube took too long to answer.") from None
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def _yt_error(stderr: str) -> str:
    s = stderr.lower()
    if "private video" in s:
        return "That YouTube video is private."
    if "sign in to confirm your age" in s or "age-restricted" in s:
        return "That YouTube video is age-restricted; yt-dlp cannot read it without signing in."
    if "members-only" in s or "join this channel" in s:
        return "That YouTube video is for channel members only."
    if "video unavailable" in s or "has been removed" in s:
        return "That YouTube video is unavailable (removed or blocked in this region)."
    if "sign in to confirm you" in s and "bot" in s:
        return "YouTube asked to confirm this is not a bot. Try again later, or paste the transcript instead."
    if "getaddrinfo" in s or "unable to download webpage" in s or "timed out" in s or "urlopen error" in s:
        return "Could not reach YouTube. Check the internet connection."
    return "yt-dlp could not read that video: " + (stderr.strip().splitlines() or ["unknown error"])[-1][:300]


def _pick_track(info: dict) -> tuple[str, str, bool] | None:
    """(language key, method, is_auto): manual Hindi, manual English, any manual; then the auto-generated track in
    the video's own language (Hindi, then English, then any) — not machine-translated ones."""
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat" and v}
    auto = {k: v for k, v in (info.get("automatic_captions") or {}).items() if v}

    def first(keys, prefixes):
        for p in prefixes:
            for k in keys:
                if k == p or k.lower().startswith(p.lower() + "-"):
                    return k
        return None

    k = first(manual, ["hi", "en"]) or (sorted(manual)[0] if manual else None)
    if k:
        return k, f"subtitles:{k.split('-')[0]}", False
    if auto:
        orig = [x for x in auto if x.endswith("-orig")]  # the spoken language, untranslated
        if orig:
            return orig[0], f"auto-subtitles:{orig[0].split('-')[0]}", True
        lang = (info.get("language") or "").split("-")[0]
        k = first(auto, [lang] if lang else []) or first(auto, ["hi", "en"])
        if k:
            return k, f"auto-subtitles:{k.split('-')[0]}", True
    return None


def fetch_youtube(source: dict, work_dir: Path, on_log=_noop, register=_noop) -> dict:
    vid = youtube_id(source["value"])
    url = f"https://www.youtube.com/watch?v={vid}"
    on_log("Reading the YouTube video's details")
    r = _ytdlp(["--dump-single-json", "--skip-download", url], register, timeout=120)
    if r.returncode != 0 or not r.stdout.strip():
        raise SourceError(_yt_error(r.stderr))
    try:
        info = json.loads(r.stdout)
    except ValueError:
        raise SourceError("yt-dlp gave an answer that could not be read.") from None
    title = info.get("title") or vid
    duration = float(info.get("duration") or 0)
    pick = _pick_track(info)
    if pick:
        key, method, is_auto = pick
        on_log(f"Downloading {'auto-generated ' if is_auto else ''}{_lang_name(key)} subtitles")
        for f in work_dir.glob(f"{vid}*.json3"):
            f.unlink()
        for f in work_dir.glob(f"{vid}*.vtt"):
            f.unlink()
        args = ["--skip-download", "--sub-langs", key, "--sub-format", "json3/vtt/best",
                "--write-auto-subs" if is_auto else "--write-subs", "-o", str(work_dir / "%(id)s.%(ext)s"), url]
        r = _ytdlp(args, register, timeout=300)
        files = sorted(work_dir.glob(f"{vid}*.json3")) or sorted(work_dir.glob(f"{vid}*.vtt"))
        if r.returncode == 0 and files:
            raw = files[0].read_text(encoding="utf-8", errors="replace")
            text = parse_json3(raw) if files[0].suffix == ".json3" else parse_vtt(raw)
            if len(text) > 40:
                return _result(source, title, text, method, key)
        on_log("The subtitles could not be read; using the audio instead")
    lang = (info.get("language") or "").split("-")[0] or "auto"   # the spoken language when YouTube knows it
    return _youtube_whisper(source, vid, url, title, duration, work_dir, on_log, register, lang)


def _lang_name(key: str) -> str:
    return {"hi": "Hindi", "en": "English"}.get(key.split("-")[0], key)


def whisper_python() -> str:
    se = Path(settings.load().get("speech_engine_dir") or "")
    py = se / "venv" / "Scripts" / "python.exe"
    return str(py) if py.exists() else ""


def _youtube_whisper(source, vid, url, title, duration, work_dir: Path, on_log, register, language="auto") -> dict:
    py = whisper_python()
    if not py:
        raise SourceError("This video has no subtitles, and Whisper (from the speech engine) is not set up to "
                          "transcribe its audio. Paste a transcript instead, or set the speech engine folder.")
    on_log("No subtitles: downloading the audio only")
    for f in work_dir.glob(f"{vid}.audio.*"):
        f.unlink()
    r = _ytdlp(["-f", "bestaudio[ext=m4a]/bestaudio/best", "-o", str(work_dir / f"{vid}.audio.%(ext)s"), url],
               register, timeout=3600)
    audio = sorted(p for p in work_dir.glob(f"{vid}.audio.*") if not p.name.endswith(".part"))
    if r.returncode != 0 or not audio:
        raise SourceError(_yt_error(r.stderr))
    return transcribe(audio[0], work_dir, on_log, register, source=source, title=title, duration=duration,
                      language=language)


def transcribe(audio: Path, work_dir: Path, on_log=_noop, register=_noop, *, source: dict | None = None,
               title: str = "", duration: float = 0.0, language: str = "auto") -> dict:
    py = whisper_python()
    if not py:
        raise SourceError("Whisper (from the speech engine) is not set up.")
    out = work_dir / (audio.stem + ".whisper.txt")
    total_min = f" of {duration / 60:.0f} min" if duration else ""
    on_log(f"Transcribing the audio{total_min} with Whisper (on the CPU: about 10–20 min per hour of audio)")
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen([py, str(WHISPER_SCRIPT), str(audio), str(out), language], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                            creationflags=_NO_WINDOW)
    register(proc)
    tail, lang = [], ("" if language == "auto" else language)
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("@@INFO "):
            parts = line.split()
            duration = float(parts[1]) or duration
            lang = parts[2]
        elif line.startswith("@@SEG "):
            done = float(line.split()[1])
            if duration:
                on_log(f"Transcribing audio: {done / 60:.0f} of {duration / 60:.0f} min")
        elif line and not line.startswith("@@"):
            tail = (tail + [line])[-6:]
    code = proc.wait()
    if code != 0 or not out.exists():
        raise SourceError("Whisper could not transcribe the audio: " + " ".join(tail)[-300:])
    text = out.read_text(encoding="utf-8")
    src = source or {"kind": "file", "value": str(audio)}
    return _result(src, title or audio.stem, text, "whisper", lang)


def parse_json3(raw: str) -> str:
    """YouTube json3 captions -> text: one line per caption event (auto-generated captions have no punctuation,
    so these short phrases are the only natural boundaries), a blank line after a pause of 2 s or more."""
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    paras, cur, last_end = [], [], None
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ")
        text = _clean_caption(text)
        if not text:
            continue
        start = ev.get("tStartMs", 0) / 1000
        if cur and last_end is not None and start - last_end >= 2.0:
            paras.append("\n".join(cur))
            cur = []
        if not cur or text != cur[-1]:
            cur.append(text)
        last_end = start + ev.get("dDurationMs", 0) / 1000
    if cur:
        paras.append("\n".join(cur))
    return "\n\n".join("\n".join(_squash(x) for x in p.split("\n")) for p in paras if p.strip())


_VTT_TIME = re.compile(r"(\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->\s*(\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}")


def _ts(s: str) -> float:
    parts = s.replace(",", ".").split(":")
    return sum(float(p) * 60 ** i for i, p in enumerate(reversed(parts)))


def parse_vtt(raw: str) -> str:
    """WebVTT / SRT -> paragraphs. Rolling auto-captions (each cue repeats the previous line, then adds words) are
    collapsed so every phrase appears once."""
    blocks = re.split(r"\n\s*\n", raw.replace("\r\n", "\n").replace("\r", "\n"))
    cues = []
    for b in blocks:
        lines = [x for x in b.split("\n") if x.strip()]
        tline = next((x for x in lines if _VTT_TIME.search(x)), None)
        if not tline:
            continue
        a, b2 = [t.strip().split(" ")[0] for t in tline.split("-->")]
        body = lines[lines.index(tline) + 1:]
        text_lines = [_clean_caption(x) for x in body]
        text_lines = [x for x in text_lines if x]
        if text_lines:
            cues.append((_ts(a), _ts(b2), text_lines))
    out_lines: list[tuple[float, str]] = []
    for start, end, lines in cues:
        for ln in lines:
            if out_lines and (ln == out_lines[-1][1]):
                continue
            if out_lines and ln.startswith(out_lines[-1][1]) and len(ln) > len(out_lines[-1][1]):
                out_lines[-1] = (out_lines[-1][0], ln)  # the same line, growing
                continue
            if any(ln == prev for _, prev in out_lines[-3:]):
                continue
            out_lines.append((start, ln))
    paras, cur, last = [], [], None
    for start, ln in out_lines:
        if cur and last is not None and start - last >= 3.0:
            paras.append(" ".join(cur))
            cur = []
        cur.append(ln)
        last = start
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(_squash(p) for p in paras)


def _clean_caption(s: str) -> str:
    s = re.sub(r"<\d{2}:\d{2}:\d{2}[.,]\d{3}>", "", s)          # inline word timings
    s = re.sub(r"</?[a-zA-Z][^>]*>", "", s)                     # <c>, <i>, <font ...>
    s = html.unescape(s)
    s = re.sub(r"\[(?:music|applause|laughter|संगीत|तालियां|तालियाँ|हंसी)[^\]]*\]", "", s, flags=re.I)
    s = re.sub(r"^\s*(?:WEBVTT|Kind:|Language:|NOTE\b).*$", "", s)
    s = re.sub(r"^\s*\d+\s*$", "", s)                           # SRT counters
    return re.sub(r"\s+", " ", s).strip(" -")


def _squash(p: str) -> str:
    """Drop immediate word-level repeats that rolling captions leave at joins ("the limit the limit is")."""
    words = p.split()
    out: list[str] = []
    i = 0
    while i < len(words):
        rep = False
        for n in (8, 6, 5, 4, 3):
            if i + n <= len(words) and len(out) >= n and out[-n:] == words[i:i + n]:
                i += n
                rep = True
                break
        if not rep:
            out.append(words[i])
            i += 1
    return " ".join(out)


# ---------------------------------------------------------------------- web pages
_DROP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button", "svg",
              "iframe", "select", "option", "template", "canvas", "figure"}
_BLOCK_TAGS = {"p", "div", "section", "article", "main", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
               "blockquote", "pre", "dd", "dt", "table", "ul", "ol", "caption"}   # td/th: cells of one row line
_JUNK_CLASS = re.compile(r"(?:^|[\s_-])(?:nav|menu|breadcrumb|footer|header|sidebar|share|social|advert|ads?|"
                         r"banner|promo|related|recommend|popup|modal|cookie|subscribe|newsletter|comment|toc|"
                         r"login|signup|faq-widget)(?:$|[\s_-])", re.I)


class _Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[tuple[str, str, int]] = []   # (text, tag kind, link chars)
        self.cur: list[str] = []
        self.cur_link = 0
        self.skip = 0
        self.stack: list[tuple[str, bool]] = []
        self.title = ""
        self.in_title = False
        self.in_link = 0
        self.kind = "p"
        self.math: list[str] = []
        self.in_math = 0

    def _flush(self):
        text = re.sub(r"\s+", " ", "".join(self.cur)).strip()
        if text:
            self.lines.append((text, self.kind, self.cur_link))
        self.cur, self.cur_link, self.kind = [], 0, "p"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("meta", "link", "img", "input", "hr", "br", "wbr"):  # void elements: nothing to close
            if tag == "img" and not self.skip and a.get("alt") and re.search(r"[=^\\]", a["alt"]):
                self.cur.append(" " + a["alt"] + " ")      # formula images keep their TeX alt text
            elif tag == "br" and not self.skip:
                self._flush()
            return
        junk = tag in _DROP_TAGS or bool(_JUNK_CLASS.search(" ".join(filter(None, [a.get("class"), a.get("id"),
                                                                              a.get("role")]))))
        if a.get("aria-hidden") == "true" or a.get("hidden") is not None:
            junk = True
        self.stack.append((tag, junk))
        if junk:
            self.skip += 1
            return
        if tag == "title":
            self.in_title = True
        if tag == "math":
            self.in_math += 1
            alt = a.get("alttext") or ""
            if alt:
                self.math.append(alt)
        if tag in _BLOCK_TAGS:
            self._flush()
            self.kind = {"li": "li", "tr": "td"}.get(tag, "h" if tag in ("h1", "h2", "h3", "h4") else "p")
        if tag == "a":
            self.in_link += 1
        if tag in ("td", "th") and self.cur:
            self.cur.append(" | ")

    def handle_endtag(self, tag):
        while self.stack:
            t, junk = self.stack.pop()
            if junk:
                self.skip = max(0, self.skip - 1)
            elif t == "title":
                self.in_title = False
            elif t == "math":
                self.in_math = max(0, self.in_math - 1)
                if self.math:  # prefer the TeX/alt text of a formula over its MathML pieces
                    self.cur.append(" " + self.math.pop() + " ")
            elif t == "a":
                self.in_link = max(0, self.in_link - 1)
            if t in _BLOCK_TAGS and not self.skip:
                self._flush()
            if t == tag:
                break

    def handle_data(self, data):
        if self.in_title and not self.title:
            self.title = data.strip()
        if self.skip or self.in_title:
            return
        if self.in_math and self.math:
            return
        if data.strip():
            self.cur.append(data)
            if self.in_link:
                self.cur_link += len(data.strip())


def extract_html(raw: str) -> tuple[str, str]:
    """(title, text) of a page: headings, paragraphs, list items and table rows, without navigation, ads and
    link lists."""
    p = _Extract()
    try:
        p.feed(raw)
        p.close()
    except Exception:  # noqa: BLE001  malformed pages: keep what was read
        pass
    p._flush()
    lines = p.lines
    # a run of 4+ short lines that are mostly links is a menu / related-links block: drop it
    keep = [True] * len(lines)
    i = 0
    while i < len(lines):
        j = i
        while j < len(lines) and len(lines[j][0]) < 80 and lines[j][2] >= 0.6 * len(lines[j][0]):
            j += 1
        if j - i >= 4:
            for k in range(i, j):
                keep[k] = False
            i = j
        else:
            i += 1
    out, seen = [], set()
    for (text, kind, link), k in zip(lines, keep):
        if not k:
            continue
        if link >= 0.9 * len(text) and len(text) < 60:   # a lone link line
            continue
        if text in seen and len(text) < 120:              # repeated boilerplate
            continue
        seen.add(text)
        if kind == "h":
            out.append("\n" + text)
        elif kind == "li":
            out.append("- " + text)
        else:
            out.append(text)
    body = "\n".join(out)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    title = re.sub(r"\s+", " ", p.title).strip()
    return title, body


def fetch_url(source: dict, on_log=_noop, timeout: float = 30) -> dict:
    url = source["value"]
    if "://" not in url:
        url = "https://" + url
    on_log(f"Reading {urllib.parse.urlparse(url).hostname}")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*",
                                               "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(8_000_000)
            ctype = r.headers.get("Content-Type", "")
            charset = r.headers.get_content_charset()
    except urllib.error.HTTPError as e:
        raise SourceError(f"The page answered {e.code} ({e.reason}). Check the link, or paste the text.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"Could not open the page ({getattr(e, 'reason', e)}). Check the internet connection.") from None
    if "pdf" in ctype.lower() or raw[:5] == b"%PDF-":
        raise SourceError("That link is a PDF: download it and add it as a file instead.")
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4000], re.I)
        charset = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    try:
        text = raw.decode(charset, errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")
    title, body = extract_html(text)
    if len(body) < 200:
        raise SourceError("Hardly any text could be read from that page (it may need JavaScript or a login). "
                          "Copy the text and paste it instead.")
    return _result(source, title, body, "html")


# ---------------------------------------------------------------------- files
def read_text_file(path: Path) -> str:
    data = path.read_bytes()
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", errors="replace")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def read_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError, OSError):
        raise SourceError("That .docx file could not be opened.") from None
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        p = re.sub(r"<w:tab/>", "\t", p)
        p = re.sub(r"<w:br/>", "\n", p)
        text = "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", p, re.S))
        text = html.unescape(text).strip()
        if text:
            paras.append(text)
    return "\n".join(paras)


def read_pdf_text(path: Path, max_bytes: int = 60_000_000) -> str:
    """Best-effort text from simple PDFs (FlateDecode content streams with literal strings), standard library only.
    Returns "" when it cannot do better than guessing (CID/custom fonts, Devanagari, images): never raises."""
    try:
        data = path.read_bytes()[:max_bytes]
    except OSError:
        return ""
    chunks = []
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            break
        dict_area = data[max(0, m.start() - 400):m.start()]
        raw = data[start:end]
        if b"FlateDecode" in dict_area:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                try:
                    raw = zlib.decompressobj().decompress(raw)
                except zlib.error:
                    continue
        elif b"/Filter" in dict_area:
            continue
        if b"BT" not in raw:
            continue
        chunks.append(_pdf_text_ops(raw))
    text = "\n".join(c for c in chunks if c.strip())
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # readable? mostly letters/digits/space (custom font encodings come out as symbol soup)
    if not text:
        return ""
    good = sum(1 for c in text if c.isalnum() or c.isspace() or c in ".,;:()-=+/'\"?!%")
    return text if good / len(text) > 0.85 and len(text) > 200 else ""


def _pdf_text_ops(content: bytes) -> str:
    out, line = [], []
    for m in re.finditer(rb"\((?:\\.|[^\\)])*\)\s*Tj|\[(?:[^\]]*)\]\s*TJ|T\*|ET|Td|TD|'|\"", content):
        tok = m.group(0)
        if tok.endswith(b"Tj"):
            line.append(_pdf_str(tok[:tok.rfind(b")") + 1]))
        elif tok.endswith(b"TJ"):
            for s in re.finditer(rb"\((?:\\.|[^\\)])*\)|(-?\d+(?:\.\d+)?)", tok):
                if s.group(0).startswith(b"("):
                    line.append(_pdf_str(s.group(0)))
                elif s.group(1) and float(s.group(1)) < -200:
                    line.append(" ")
        else:
            if line:
                out.append("".join(line))
                line = []
    if line:
        out.append("".join(line))
    return "\n".join(out)


def _pdf_str(lit: bytes) -> str:
    s = lit[1:-1]
    s = re.sub(rb"\\([nrtbf()\\])", lambda m: {b"n": b"\n", b"r": b"", b"t": b"\t", b"b": b"", b"f": b"",
                                                 b"(": b"(", b")": b")", b"\\": b"\\"}[m.group(1)], s)
    s = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8) & 0xFF]), s)
    return s.decode("latin-1", errors="replace")


def fetch_file(source: dict, on_log=_noop) -> dict:
    path = Path(source["value"].strip().strip('"'))
    if not path.exists() or not path.is_file():
        raise SourceError(f"File not found: {path}")
    ext = path.suffix.lower()
    title = path.stem.replace("_", " ").replace("-", " ")
    on_log(f"Reading {path.name}")
    if ext in (".txt", ".md", ".text", ".markdown", ""):
        return _result(source, title, read_text_file(path), "file")
    if ext in (".srt", ".vtt"):
        return _result(source, title, parse_vtt(read_text_file(path)), "file")
    if ext == ".docx":
        return _result(source, title, read_docx(path), "file")
    if ext in (".html", ".htm"):
        t, body = extract_html(read_text_file(path))
        return _result(source, t or title, body, "file")
    if ext == ".pdf":
        text = read_pdf_text(path)
        if len(text) < 500:
            on_log("The PDF's text could not be read here; Claude will read the PDF itself")
            return _result(source, title, "", "pdf", path=str(path))
        return _result(source, title, text, "pdf", path=str(path))
    if ext in (".mp3", ".m4a", ".wav", ".webm", ".ogg", ".mp4", ".mkv"):
        raise SourceError("Audio and video files: add the YouTube link instead, or transcribe it first.")
    raise SourceError(f"{ext} files are not supported; use .txt, .pdf, .docx, .srt or .vtt.")


# ---------------------------------------------------------------------- classroom chatter
# Each rule: (reason, pattern). A line is removed only when, after removing what the rules match, nothing with
# subject content is left. Patterns are matched on a lower-cased, punctuation-light copy of the line.
_V = r"(?:bach+o+n?|bachch?o+n?|बच्चों|बच्चो|students?|friends|dosto+n?|दोस्तों|guys|everyone|sab(?:hi)? log|सब लोग)"
_RULES: list[tuple[str, str]] = [
    ("greeting", r"\b(?:hello|hi|hey|namaste|namaskar|good (?:morning|afternoon|evening)|welcome back|welcome)\b"
                 r"|नमस्ते|नमस्कार|हेलो|हैलो|\bहाय\b|आदाब|स(?:त)? श्री अकाल|गुड (?:मॉर्निंग|मोर्निंग|आफ्टरनून|इवनिंग)"
                 r"|स्वागत (?:करता|करती|करते|है)|वेलकम"),
    ("greeting", r"\bkya haal(?: chaal| chal)?(?: hai| h)?\b|\bkaise ho\b|\bkaise hain(?: aap)?(?: sab)?\b|\bhow are you\b"
                 r"|\bsab (?:badhiya|theek|thik|mast)\b|हाल ?चाल|क्या हाल|कैसे हो|कैसे हैं (?:आप|सब)|सब बढ़िया|सब ठीक"),
    ("attendance", r"\b(?:sab|sabhi|everyone|all)\b.{0,15}\b(?:aa gaye|aa gye|aagaye|join|joined|aa jao|aa jaiye|here)\b"
                   r"|\b(?:jo|jitne) (?:log|bache|bacche)? ?(?:aa gaye|join kar)|\blog (?:aa|join) (?:rahe|ho rahe)\b"
                   r"|\bthoda wait karte\b|\b(?:1|2|ek|do) (?:minute|min) wait\b|सब आ गए|आ गए हैं|जॉइन|ज्वाइन"
                   r"|थोड़ा (?:सा )?वेट"),
    ("audio-check", r"\b(?:awaaz|awaz|aawaz|voice|audio|sound)\b.{0,20}\b(?:aa rahi|aa rhi|aa raha|clear|theek|thik|"
                    r"audible|sunai)\b|\bcan you hear me\b|\bam i audible\b|\b(?:screen|board|slide|video)\b.{0,15}\b"
                    r"(?:dikh rahi|dikh rha|dikh raha|dikh rahe|visible|clear hai)\b|आवाज़ आ रही|आवाज आ रही|स्क्रीन दिख"
                    r"|(?:वॉइस|ऑडियो|आवाज़|आवाज) (?:क्लियर|साफ)"),
    ("promo", r"\blike\b.{0,20}\bshare\b|\bsubscribe\b|\bbell icon\b|\bghanti\b|\bchannel ko\b|\bnotification\b"
              r"|\btelegram\b|\bwhatsapp group\b|\bapp (?:download|link)\b|\blink (?:description|neeche|niche) mein\b"
              r"|\bdescription (?:box )?mein\b|\bdiscount\b|\bcoupon\b|\benroll\b|\bbatch (?:join|me join)\b"
              r"|सब्सक्राइब|लाइक (?:करो|करें|कर दो|कर देना|करना)|बेल आइकन|चैनल को|डिस्क्रिप्शन|टेलीग्राम|व्हाट्सएप"
              r"|डिस्काउंट|कूपन|एनरोल|प्लेटफॉर्म पे|प्लेटफॉर्म पर"),
    ("housekeeping", r"\b(?:chat|comment)(?: box| section)? (?:mein|me|mai)\b.{0,25}\b(?:batao|bataiye|likho|likhiye|"
                     r"comment karo|type karo|daalo|dalo)\b|\bcomment (?:karo|kariye|karna|kar do|kar dena)\b"
                     r"|\bdoubts?\b.{0,20}\b(?:comment|chat)\b|\bnext (?:video|class|lecture) (?:mein|me|mai)\b"
                     r"|\bmilte hain\b|\bphir milenge\b|\bsee you\b|\bbye\b|\bthank you\b|\bthanks\b|\bdhanyavad\b"
                     r"|\b(?:chalo|chaliye|toh) (?:class |lecture |video )?(?:shuru|start) (?:karte|kare|karein|krte)\b"
                     r"|\bchalu kare?\b|\bshuru karte hain\b|\blet'?s (?:start|begin|get started)\b"
                     r"|\bpichli (?:class|video) (?:mein|me)\b.{0,30}\bpadha\b.{0,10}$|अगली वीडियो|मिलते हैं|धन्यवाद|शुरू करते हैं"
                     r"|कमेंट (?:करो|करें|कीजिए|सेक्शन|बॉक्स)|चैट (?:में|बॉक्स)|(?:नेक्स्ट|अगली|अगले) (?:वीडियो|क्लास|सेशन|लेक्चर)"
                     r"|चलिए शुरू|चलो शुरू|स्टार्ट करते हैं|बाय बाय|थैंक यू"),
    ("filler", r"^(?:ok(?:ay)?|theek hai|thik hai|right|haan|ha|hmm+|achha|acha|accha|chalo|so|toh|to|yes|no|"
               r"samajh (?:aaya|aa gaya|gaye)|samjhe|got it|clear|ठीक है|हाँ|अच्छा|चलो|समझ आया|समझे)"
               r"(?:[\s?!.,]+(?:ok(?:ay)?|theek hai|thik hai|right|haan|achha|acha|samjhe|clear|na|hai na|ठीक है|हाँ|समझे))*$"),
]
_RULES_C = [(r, re.compile(p, re.I)) for r, p in _RULES]
_TAG = re.compile(r"^\s*(?:\[[^\]]{1,30}\]|\(\s*(?:music|applause|laughs?|inaudible)\s*\))\s*$", re.I)
_TIMESTAMP = re.compile(r"^\s*(?:\(?\d{1,2}:\d{2}(?::\d{2})?\)?\s*[-–:]?\s*)+")
_LEAD_VOCATIVE = re.compile(r"^\s*(?:(?:to|toh|so|ok(?:ay)?|achha|acha|chalo|dekho|dekhiye|देखो|तो|चलो)[\s,]+)?"
                            + _V + r"\s*[,!:]?\s+", re.I)
_CONTENT_HINT = re.compile(r"[=+^/]|\d|\b(?:limit|derivative|function|equation|formula|theorem|value|graph|"
                           r"matlab|means|defin|example|proof|slope|tangent|x|y|f\(|sin|cos|tan|log|integral|"
                           r"angle|triangle|area|force|energy|cell|atom|history|empire|king|war|year|centur)\w*",
                           re.I)


def _split_sentences(line: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।])\s+", line.strip())
    return [p for p in parts if p.strip()]


def _chatter_reason(sentence: str) -> str:
    """The reason this sentence is chatter, or "" if it may carry content. Removes only sentences that are
    short and whose words are (almost) all explained by chatter patterns."""
    s = sentence.strip()
    if not s:
        return ""
    if _TAG.match(s):
        return "tag"
    low = re.sub(r"\s+", " ", s.lower()).strip()
    words = re.findall(r"[\wऀ-ॿ']+", low)
    if not words:
        return "filler" if re.fullmatch(r"[\s?!.,…-]+", s) else ""
    if len(words) > 22:
        return ""  # long sentences are teaching, even if they mention "comment" or "chalo"
    reason = ""
    rest = re.sub(r"[?!.,…;:]+", " ", low).strip()
    for r, rx in _RULES_C:
        if rx.search(rest):
            reason = reason or r
            rest = rx.sub(" ", rest)
    if not reason:
        return ""
    # what is left after the chatter must be only glue words for the sentence to go
    left = [w for w in re.findall(r"[\wऀ-ॿ']+", rest) if w not in _GLUE]
    if _CONTENT_HINT.search(rest) and len(left) > 1:
        return ""
    # promo / housekeeping / checks are strong signals: tolerate more leftover words than a greeting
    tolerance = max(3, len(words) // 2) if reason in ("promo", "housekeeping", "audio-check", "attendance")         else max(2, len(words) // 4)
    return reason if len(left) <= tolerance else ""


_GLUE = set("""to toh so ok okay and aur or ya ki ke ka ko ne se me mein mai main hai hain h ho hoon tha the thi
haan ha na hai na ji aap tum hum ham sab sabhi log logo logon kya kaise jo bhi ab abhi phir fir chalo chaliye
bacho bachon bachcho bachchon students student friends guys everyone dosto doston aaj mera meri mere apna apni
is us ye yeh wo woh yahan wahan the a an of in on is are you we i it this that please jaldi jaldi se zara thoda
bahut sahi bilkul ek do teen agar lage lagi laga karna karo karein kariye karte kar dena dabana daba mat
bhoolna bhulna bhool video videos achha acha accha pasand aaye aaya share like aapko tumko humein hamein bhai
yaar bye
तो और है हैं हो के की का को में से भी अब फिर आप हम सब लोग आज क्या जी ना बच्चों दोस्तों मेरी मेरा यह ये वो
लोगों मैं हूं हूँ करता करती करते करने वाले वाली हम आपका आपकी आपको आपके इस उस यहाँ यहां पे पर जहां जहाँ बात
सेशन वीडियो क्लास यारा यार भाई गाइज़ गाइस एंड इज़ इज दिस ऑल एवरीवन जल्दी से जरूर ज़रूर बहुत अच्छे अच्छा""".split())


def prefilter(text: str) -> tuple[str, list[dict]]:
    """Remove classroom and YouTube chatter that clearly carries no subject content: greetings, attendance,
    audio/screen checks, like/subscribe, chat/comment housekeeping, sign-offs, lone fillers, [Music] tags,
    timestamps. A leading vocative ("toh bacho, ...") is stripped when real content follows. Conservative: when
    unsure, the line stays (Claude does the careful pass). Returns (kept text, removed [{text, reason}])."""
    removed: list[dict] = []
    out_paras = []
    for para in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        out_lines = []
        for line in para.split("\n"):
            raw_line = line
            line = _TIMESTAMP.sub("", line).strip()
            if not line:
                if raw_line.strip():
                    removed.append({"text": raw_line.strip(), "reason": "tag"})
                continue
            kept = []
            for sent in _split_sentences(line):
                reason = _chatter_reason(sent)
                if reason:
                    removed.append({"text": sent.strip(), "reason": reason})
                    continue
                m = _LEAD_VOCATIVE.match(sent)
                if m and len(sent) - m.end() > 12:
                    sent = sent[m.end()].upper() + sent[m.end() + 1:] if sent[m.end()].isascii() else sent[m.end():]
                kept.append(sent.strip())
            if kept:
                out_lines.append(" ".join(kept))
        if out_lines:
            out_paras.append("\n".join(out_lines))
    return "\n\n".join(out_paras), removed
