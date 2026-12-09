"""Hand a script to the open Video Studio window, which fills its form and generates it in view:

    .venv-app\\Scripts\\python -m studio.send script.txt [--ratio 9:16] [--engine sarvam --voice ...] [...]

Options not given keep what the window last used. Needs the window to be open (it writes its port to
%LOCALAPPDATA%\\VideoStudio\\window.json).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import settings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="studio.send")
    ap.add_argument("script", nargs="?", help="a plain-text script file (Create video)")
    ap.add_argument("--write", action="store_true", help="send sources to the Script Writer tab instead")
    ap.add_argument("--source", action="append", default=[],
                    help="Script Writer source: a YouTube or web link, a file path, or text:<words> (repeatable)")
    ap.add_argument("--topic")
    ap.add_argument("--audience")
    ap.add_argument("--english-words", choices=["devanagari", "roman"])
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--extra")
    for opt in ("ratio", "style", "palette", "font", "engine", "model", "voice", "language", "handle", "name", "visuals"):
        ap.add_argument(f"--{opt}")
    ap.add_argument("--quality", type=int)
    ap.add_argument("--fps", type=int)
    ap.add_argument("--pace", type=float)
    a = ap.parse_args(argv)
    try:
        port = json.loads((settings.HOME / "window.json").read_text(encoding="utf-8"))["port"]
    except (OSError, ValueError, KeyError):
        print("Video Studio is not open: start it from the desktop shortcut first.")
        return 1
    if a.write:
        srcs = []
        for v in a.source:
            if v.startswith("text:"):
                srcs.append({"kind": "text", "value": v[5:]})
            elif "youtube.com" in v or "youtu.be" in v:
                srcs.append({"kind": "youtube", "value": v})
            elif v.startswith(("http://", "https://")):
                srcs.append({"kind": "url", "value": v})
            else:
                srcs.append({"kind": "file", "value": str(Path(v).resolve())})
        brief = {"sources": srcs, "topic": a.topic or "", "audience": a.audience, "language": a.language,
                 "english_words": a.english_words, "engine": a.engine, "style": a.style, "extra": a.extra,
                 "duration_s": a.minutes * 60 if a.minutes else None}
        body = {"write": {k: v for k, v in brief.items() if v is not None}}
        return _post(port, body, "Sent. The Video Studio window will start writing in a few seconds.")
    if not a.script:
        ap.error("give a script file, or --write with --source and --topic")
    form = dict(settings.load().get("last") or {})
    form.pop("voice_by_engine", None)
    form["script"] = Path(a.script).read_text(encoding="utf-8")
    for k, v in vars(a).items():
        if k != "script" and v is not None:
            form[k] = v
    return _post(port, form, "Sent. The Video Studio window will start it in a few seconds.")


def _post(port: int, body: dict, ok: str) -> int:
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/remote", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"The window refused it: {e.read().decode('utf-8', 'replace')[:300]}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"Could not reach the window on port {port}: {e}")
        return 1
    print(ok)
    return 0


if __name__ == "__main__":
    sys.exit(main())
