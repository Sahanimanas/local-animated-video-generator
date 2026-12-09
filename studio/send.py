"""Hand a script to the open Video Studio window, which fills its form and generates it in view:

    .venv-app\\Scripts\\python -m studio.send script.txt [--ratio 9:16] [--engine sarvam --voice ...] [...]

Options not given keep what the window last used. Needs the window to be open (it writes its port to
%LOCALAPPDATA%\\VideoStudio\\window.json).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from . import settings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="studio.send")
    ap.add_argument("script", help="a plain-text script file")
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
    form = dict(settings.load().get("last") or {})
    form.pop("voice_by_engine", None)
    form["script"] = Path(a.script).read_text(encoding="utf-8")
    for k, v in vars(a).items():
        if k != "script" and v is not None:
            form[k] = v
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/remote", data=json.dumps(form).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            json.loads(r.read())
    except Exception as e:  # noqa: BLE001
        print(f"Could not reach the window on port {port}: {e}")
        return 1
    print("Sent. The Video Studio window will start it in a few seconds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
