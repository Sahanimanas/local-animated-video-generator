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
ROOT = Path(__file__).resolve().parent.parent
BLENDER_TESTED = (4, 5)   # backends/blender is written against Blender 4.5 LTS
GPU_PREFS = r"Software\Microsoft\DirectX\UserGpuPreferences"
NO_WINDOW = getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0)
CYCLES_PROBE = (  # run inside Blender: which Cycles GPU devices it sees, as one JSON line
    "import bpy, json\n"
    "p = bpy.context.preferences.addons['cycles'].preferences\n"
    "out = {}\n"
    "for t in ('OPTIX', 'CUDA', 'HIP'):\n"
    "    try:\n"
    "        out[t] = [d.name for d in p.get_devices_for_type(t) if d.type == t]\n"
    "    except Exception:\n"
    "        out[t] = []\n"
    "print('LAVG-CYCLES ' + json.dumps(out), flush=True)\n")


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


def run(cmd: list, timeout: int = 60) -> str:
    import subprocess
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
                              encoding="utf-8", errors="replace").stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def blender_version(line: str):
    """(major, minor) from "Blender 4.5.10 LTS", or None."""
    import re
    m = re.match(r"\s*Blender\s+(\d+)\.(\d+)", line or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def gpu_preference(exe: str, prefs: dict):
    """Windows' per-app GPU choice for exe: 0 let Windows decide, 1 power saving, 2 high performance; None unset."""
    want = os.path.normcase(os.path.normpath(exe))
    for name, data in prefs.items():
        if os.path.normcase(os.path.normpath(name)) == want:
            for part in str(data).split(";"):
                k, _, v = part.partition("=")
                if k.strip() == "GpuPreference" and v.strip().isdigit():
                    return int(v)
    return None


def disk_check(free: int, where: str):
    gb = free / 1e9
    detail = f"{gb:.0f} GB free on {where}: Blender writes a PNG per frame (~1 to 3 MB at 1080p) before encoding"
    if gb < 5:
        return check("Documentary", "Free disk", "fail", detail, "Free at least 20 GB, or move the project to a bigger drive.")
    if gb < 20:
        return check("Documentary", "Free disk", "warn", detail, "A long 1080p build can need 20 GB or more while it runs.")
    return check("Documentary", "Free disk", "ok", detail)


def registry_values(key: str) -> dict:
    out = {}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            i = 0
            while True:
                try:
                    name, data, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                out[name] = data
                i += 1
    except (ImportError, OSError):
        pass
    return out


def documentary_checks() -> list:
    """Blender, FFmpeg and the GPU: only documentary builds need them, so a missing one is a warning."""
    import shutil
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from pipeline import tools
    out = []
    blender = tools.blender()
    if not blender:
        out.append(check("Documentary", "Blender", "warn", "not found: documentary 3D scenes need it",
                         "winget install --id BlenderFoundation.Blender.LTS.4.5 -e  (or set LAVG_BLENDER to blender.exe)"))
    else:
        line = tools.version(blender)
        ver = blender_version(line)
        good = ver is not None and ver[:2] == BLENDER_TESTED
        out.append(check("Documentary", "Blender", "ok" if good else "warn", f"{line or 'unknown version'} at {blender}",
                         "" if good else "The 3D templates are written for Blender 4.5 LTS; other versions may break them."))
    for name, fix in (("ffmpeg", "winget install --id Gyan.FFmpeg -e  (or set LAVG_FFMPEG to ffmpeg.exe)"),
                      ("ffprobe", "it comes with FFmpeg: winget install --id Gyan.FFmpeg -e")):
        exe = getattr(tools, name)()
        if exe:
            out.append(check("Documentary", name, "ok", f"{tools.version(exe, '-version').split(' Copyright')[0]} at {exe}"))
        else:
            out.append(check("Documentary", name, "warn", "not found: documentary builds join their clips with it", fix))
    try:
        out.append(disk_check(shutil.disk_usage(ROOT).free, ROOT.anchor or str(ROOT)))
    except OSError:
        pass

    smi = shutil.which("nvidia-smi") or r"C:\Windows\System32\nvidia-smi.exe"
    rows = [r.split(", ") for r in run([smi, "--query-gpu=name,memory.total,driver_version",
                                        "--format=csv,noheader"], 30).strip().splitlines() if r.strip()]
    if rows and len(rows[0]) == 3:
        name, mem, drv = rows[0]
        out.append(check("GPU", "NVIDIA GPU", "ok", f"{name}, {mem}, driver {drv}"))
    else:
        out.append(check("GPU", "NVIDIA GPU", "warn", "none found (nvidia-smi did not answer)",
                         "Without an NVIDIA GPU, Blender renders on the CPU or iGPU: expect it to be several times slower."))
    if blender:
        pref = gpu_preference(blender, registry_values(GPU_PREFS))
        if pref == 2:
            out.append(check("GPU", "Blender on the NVIDIA GPU", "ok", "Windows Graphics settings: High performance"))
        else:
            what = {None: "not set", 0: "Let Windows decide", 1: "Power saving"}.get(pref, f"GpuPreference={pref}")
            out.append(check("GPU", "Blender on the NVIDIA GPU", "warn", f"Windows Graphics settings: {what}, so EEVEE may run on the iGPU",
                             f"Settings > System > Display > Graphics > add {blender} > Options > High performance."))
        text = run([blender, "-b", "--factory-startup", "--python-expr", CYCLES_PROBE], 120)
        found = next((ln[len("LAVG-CYCLES "):] for ln in text.splitlines() if ln.startswith("LAVG-CYCLES ")), None)
        if found is None:
            out.append(check("GPU", "Cycles devices", "warn", "Blender did not answer the device probe",
                             "Cycles may fall back to the CPU; EEVEE (the default) is unaffected."))
        else:
            devs = json.loads(found)
            best = next((t for t in ("OPTIX", "CUDA", "HIP") if devs.get(t)), None)
            out.append(check("GPU", "Cycles devices", "ok" if best else "warn",
                             f"{best}: {', '.join(devs[best])}" if best else "no GPU device: Cycles would render on the CPU",
                             "" if best else "Update the NVIDIA driver; Cycles needs CUDA or OptiX on the GTX 1650."))
    return out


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
    try:
        out += documentary_checks()
    except Exception as e:  # noqa: BLE001  (never let these hide the checks above)
        out.append(check("Documentary", "checks", "warn", f"could not run: {e!r}"))
    return out


if __name__ == "__main__":
    try:
        result = main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Exception as e:  # noqa: BLE001
        result = [check("Interpreter", "doctor", "fail", f"the check itself failed: {e!r}")]
    print("LAVG-DOCTOR " + json.dumps(result), flush=True)
