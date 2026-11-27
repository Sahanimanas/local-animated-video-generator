"""Checks run inside the engine Python: packages, fonts as Manim sees them, the Kokoro model.

    python runner/doctor_check.py [voice]

Prints one line, "LAVG-DOCTOR <json>": a list of {group, name, status: ok|warn|fail, detail, fix}.
Standard library only at the top, so it reports a broken interpreter instead of crashing in it.
"""
import importlib.metadata as md
import importlib.util
import json
import os
import platform
import sys
from pathlib import Path

REPO = "hexgrad/Kokoro-82M"
ENGINE_PKGS = [  # (import name, distribution, why)
    ("manim", "manim", "draws and encodes the video"),
    ("kokoro", "kokoro", "the narrator (Kokoro-82M)"),
    ("torch", "torch", "runs the Kokoro model"),
    ("soundfile", "soundfile", "reads and writes the narration WAVs"),
    ("numpy", "numpy", "audio and geometry"),
    ("av", "av", "Manim's video and audio encoder (PyAV)"),
    ("manimpango", "ManimPango", "lays out text in Manim"),
    ("misaki", "misaki", "Kokoro's pronunciation (G2P)"),
]
FONTS = [("Segoe UI", "captions and words in Latin script"), ("Nirmala UI", "captions in Devanagari (Hindi)"),
         ("Cambria Math", "formulas")]
FIX_PKG = 'Run setup.ps1 to build .venv-engine, or: "<engine python>" -m pip install {dist}'


def check(group, name, status, detail, fix=""):
    return {"group": group, "name": name, "status": status, "detail": detail, "fix": fix}


def hf_cache() -> Path:
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        return Path(os.environ["HUGGINGFACE_HUB_CACHE"])
    home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
    return Path(home) / "hub"


def windows_fonts() -> set:
    names = set()
    try:
        import winreg
        for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
                          (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")):
            try:
                with winreg.OpenKey(root, key) as k:
                    i = 0
                    while True:
                        try:
                            names.add(winreg.EnumValue(k, i)[0])
                        except OSError:
                            break
                        i += 1
            except OSError:
                pass
    except ImportError:
        pass
    return names


def main(voice: str) -> list:
    out = []
    v = sys.version_info
    ok = (3, 9) <= (v.major, v.minor) < (3, 14)
    out.append(check("Interpreter", "Python", "ok" if ok else "warn",
                     f"{platform.python_version()} at {sys.executable}",
                     "" if ok else "Manim 0.22 and torch support Python 3.9 to 3.13; 3.11 is what setup.ps1 is tested with."))
    for mod, dist, why in ENGINE_PKGS:
        if importlib.util.find_spec(mod) is None:
            out.append(check("Packages", dist, "fail", f"not installed ({why})", FIX_PKG.format(dist=dist)))
            continue
        try:
            ver = md.version(dist)
        except md.PackageNotFoundError:
            ver = "installed"
        out.append(check("Packages", dist, "ok", f"{ver}: {why}"))
    if importlib.util.find_spec("torch") is not None:
        try:
            ver = md.version("torch")
            if "+cu" in ver:
                out.append(check("Packages", "torch build", "ok", f"{ver} (CUDA build; works on CPU too, but is ~2 GB)"))
        except md.PackageNotFoundError:
            pass

    families = None
    try:
        import manimpango
        families = set(manimpango.list_fonts())
        how = "as Manim sees them (ManimPango)"
    except Exception:  # noqa: BLE001
        reg = windows_fonts()
        how = "from the Windows font registry"
        families = {n.split(" (")[0] for n in reg}
    for font, why in FONTS:
        found = font in families or any(f.startswith(font) for f in families)
        out.append(check("Fonts", font, "ok" if found else "fail", f"{'found' if found else 'missing'} {how}: {why}",
                         "" if found else f"Install {font} (it ships with Windows 10 and 11). Without it the text falls back to another font."))

    snaps = hf_cache() / ("models--" + REPO.replace("/", "--")) / "snapshots"
    model = sorted(snaps.glob("*/kokoro-v1_0.pth")) if snaps.exists() else []
    if model:
        size = model[-1].stat().st_size / 1e6
        out.append(check("Kokoro model", "kokoro-v1_0.pth", "ok", f"{size:.0f} MB in {model[-1].parent}"))
    else:
        out.append(check("Kokoro model", "kokoro-v1_0.pth", "warn", f"not downloaded yet (looked in {snaps})",
                         "The first narration downloads it (about 330 MB): stay online for that run."))
    voices = sorted({p.stem for p in snaps.glob("*/voices/*.pt")}) if snaps.exists() else []
    if voice:
        have = voice in voices
        out.append(check("Kokoro model", f"voice {voice}", "ok" if have else "warn",
                         "downloaded" if have else "not downloaded yet",
                         "" if have else "The first narration with this voice downloads it (about 0.5 MB): stay online."))
    out.append(check("Kokoro model", "voices downloaded", "ok", ", ".join(voices) if voices else "none yet"))
    if voice[:1] not in ("", "a", "b"):
        have = importlib.util.find_spec("espeakng_loader") is not None
        out.append(check("Kokoro model", "espeak-ng", "ok" if have else "fail",
                         "installed: Kokoro reads non-English voices through it" if have else "missing: non-English voices need it",
                         "" if have else FIX_PKG.format(dist="espeakng-loader")))
    return out


if __name__ == "__main__":
    try:
        result = main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Exception as e:  # noqa: BLE001
        result = [check("Interpreter", "doctor", "fail", f"the check itself failed: {e!r}")]
    print("LAVG-DOCTOR " + json.dumps(result), flush=True)
