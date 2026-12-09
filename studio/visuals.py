"""AI scenes: Claude Code on this PC writes the video's visuals as a web page, timed to the narration.

    jobs.py -> build(...)  after the voice and timing, before the render
        visuals/  index.html (template) + kit.js/kit.css + timing.js (from the plan) + scene.js (by Claude)
        claude -p (headless), working in visuals/, allowed only to read/write files there and to run ./check,
        which renders stills of its own page so it can look at them and fix what is wrong
        then the app checks the page itself; one repair round if it still has errors
    python -m studio.visuals check <visuals dir> [T1,T2,...]   the ./check Claude runs (stills + errors + sheet)

The finished scene.js is cached by (script, timing, ratio, palette, kit version), so the same video in another
encoder or after a crash costs no Claude time. The contract between the page, the kit and the recorder is
studio/scenes/CONTRACT.md; the kit API Claude is given is studio/scenes/KIT.md.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from . import settings

KIT = Path(__file__).resolve().parent / "scenes"
CACHE = settings.HOME / "cache" / "visuals"
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
MAX_STILLS = 12


class VisualsError(RuntimeError):
    pass


# ---------------------------------------------------------------------- the page
def claude_exe(data: dict | None = None) -> str:
    data = data or settings.load()
    exe = (data.get("claude") or "").strip() or shutil.which("claude") or ""
    if not exe:
        base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        found = sorted(base.glob("Anthropic.ClaudeCode*/claude.exe")) if base.exists() else []
        exe = str(found[-1]) if found else ""
    return exe


def kit_version() -> str:
    h = hashlib.sha256()
    for name in ("kit.js", "kit.css", "template.html", "KIT.md"):
        p = KIT / name
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def timing(plan: dict, form: dict, title: str) -> dict:
    header = form.get("header") or (title.split(":")[0].strip() if title else "")
    return {
        "width": plan["width"], "height": plan["height"], "fps": plan["fps"], "duration": plan["duration"],
        "ratio": form["ratio"], "title": title, "title_end": plan.get("title_end", 0.0), "header": header,
        "handle": form.get("handle", ""), "palette": form.get("scene_palette") or "night",
        "scenes": plan["scenes"],
    }


def prepare(vdir: Path, plan: dict, form: dict, title: str) -> Path:
    vdir.mkdir(parents=True, exist_ok=True)
    for name in ("kit.js", "kit.css"):
        shutil.copyfile(KIT / name, vdir / name)
    shutil.copyfile(KIT / "template.html", vdir / "index.html")
    (vdir / "timing.js").write_text("window.TIMING = " + json.dumps(timing(plan, form, title), ensure_ascii=False,
                                                                     indent=1) + ";\n", encoding="utf-8")
    py = settings.app_python().replace("\\", "/")
    root = str(Path(__file__).resolve().parent.parent).replace("\\", "/")
    # ./check for Claude (Git Bash on Windows): stills of the page + its errors
    (vdir / "check").write_text(
        "#!/usr/bin/env bash\n"
        f'cd "{root}" && "{py}" -m studio.visuals check "{vdir.as_posix()}" "$@"\n', encoding="utf-8", newline="\n")
    return vdir / "index.html"


def cache_key(plan: dict, form: dict, title: str) -> str:
    h = hashlib.sha256()
    h.update(json.dumps(timing(plan, form, title), ensure_ascii=False, sort_keys=True).encode("utf-8"))
    h.update(kit_version().encode())
    h.update((form.get("claude_model") or "").encode())
    return h.hexdigest()[:24]


# ---------------------------------------------------------------------- checking a page
def default_times(t: dict) -> list[float]:
    times = []
    if t.get("title") and t.get("title_end", 0) > 0.5:
        times.append(round(t["title_end"] * 0.6, 2))
    for sc in t["scenes"]:
        for se in sc["sentences"]:
            times.append(round(se["start"] + 0.75 * (se["end"] - se["start"]), 2))
    if len(times) > MAX_STILLS:  # evenly spread, always keeping the last
        step = (len(times) - 1) / (MAX_STILLS - 1)
        times = [times[round(i * step)] for i in range(MAX_STILLS)]
    return times


def check(vdir: Path, times: list[float] | None = None, plan_extra: dict | None = None) -> dict:
    """Render stills of the page at `times` (default: late in every sentence) in one browser session.
    Returns {"errors": [...], "stills": [(path, t)], "sheet": path or ""}."""
    tjs = (vdir / "timing.js").read_text(encoding="utf-8")
    t = json.loads(tjs[tjs.index("=") + 1:].rstrip().rstrip(";"))
    times = times or default_times(t)
    out = vdir / "stills"  # not "check": that is the ./check script Claude runs
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    plan = {"width": t["width"], "height": t["height"], "fps": t["fps"], "duration": t["duration"],
            "visuals": str(vdir / "index.html"), "ffmpeg": settings.ffmpeg(), **(plan_extra or {})}
    plan_path = vdir / "check_plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    cmd = [settings.app_python(), "-m", "studio.render", str(plan_path), "--stills", str(out),
           ",".join(f"{x:.2f}" for x in times)]
    r = subprocess.run(cmd, cwd=str(Path(__file__).resolve().parent.parent), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=_NO_WINDOW, timeout=300)
    stills, errors, layout = [], [], {}
    for line in r.stdout.splitlines():
        if line.startswith("@@LAYOUT "):
            try:
                layout = json.loads(line[9:])
            except ValueError:
                pass
        if line.startswith("@@STILL "):
            path, _, at = line[8:].rpartition(" ")
            stills.append((path, float(at)))
        elif line.startswith("@@ERRORS "):
            try:
                errors = json.loads(line[9:])
            except ValueError:
                errors = [line[9:]]
    if r.returncode != 0 and not stills:
        errors.append("The page could not be rendered: " + (r.stderr or r.stdout).strip()[-600:])
    sheet = ""
    if stills:  # one overview image (3 columns) so a single look shows the whole video
        sheet_path = out / "sheet.png"
        cols = 3 if len(stills) > 4 else len(stills)
        tile_w = 640 if t["width"] >= t["height"] else 300
        rows = (len(stills) + cols - 1) // cols
        lst = out / "stills.txt"  # the stills as a sequence, tiled into one grid image
        lst.write_text("".join(f"file '{Path(p).as_posix()}'\nduration 1\n" for p, _ in stills), encoding="utf-8")
        subprocess.run([settings.ffmpeg(), "-nostdin", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(lst), "-vf", f"scale={tile_w}:-2,tile={cols}x{rows}:padding=6:color=white",
                        "-frames:v", "1", str(sheet_path)], capture_output=True, creationflags=_NO_WINDOW)
        sheet = str(sheet_path) if sheet_path.exists() else ""
    return {"errors": errors, "stills": stills, "sheet": sheet, "timing": t, "layout": layout}


def _report(res: dict) -> str:
    t = res["timing"]
    lines = []
    if res["errors"]:
        lines.append("PAGE ERRORS (fix these first):")
        lines += [f"  - {e}" for e in res["errors"][:10]]
    else:
        lines.append("No page errors.")
    if res.get("layout"):
        lines.append("LAYOUT PROBLEMS found by the kit (K.check) at these times:")
        for at, found in res["layout"].items():
            lines += [f"  {at}s: {x}" for x in found]
    else:
        lines.append("No layout problems found by the kit (overlaps, caption bar, off-stage).")
    if res["sheet"]:
        lines.append(f"Overview of all stills, left to right, top to bottom: {res['sheet']}")
    lines.append("Stills (time: what is being said):")
    flat = [(se["start"], se["end"], se["text"]) for sc in t["scenes"] for se in sc["sentences"]]
    for path, at in res["stills"]:
        said = next((x[2] for x in flat if x[0] <= at < x[1] + 0.5), "(title card)" if at < t.get("title_end", 0) else "")
        lines.append(f"  {at:7.2f}s  {path}  | {said[:90]}")
    return "\n".join(lines)


# ---------------------------------------------------------------------- Claude
def _system_prompt() -> str:
    kit_doc = (KIT / "KIT.md").read_text(encoding="utf-8")
    examples = []
    for ex in sorted((KIT / "examples").glob("*/scene.js")):
        script = ex.parent / "script.txt"
        said = script.read_text(encoding="utf-8").strip() if script.exists() else ""
        examples.append(f"### Example: {ex.parent.name}\nIts narration:\n```text\n{said}\n```\n"
                        f"Its scene.js:\n```js\n{ex.read_text(encoding='utf-8')}\n```")
    return f"""You are the visual director of a narrated educational video. You write ONE file, scene.js, that draws the
explanation as a web page with the scene kit (global K), exactly timed to the narration. The narration, its exact
sentence and word times, and the captions are already done; the kit already draws the background, header, handle,
progress bar, title card and the caption bar with the sentence being spoken. Your job is the picture that
EXPLAINS what is being said, changing as the narration moves on, like a good teacher's board or a documentary.

What good looks like:
- Maths and science: a presenter beside a chalkboard that works the steps line by line on the sentences that say
  them; boxed formulas for rules; number lines, factor trees, plots, diagrams drawn on as they are named; steps
  and "Yaad rakho" summary cards at the end. Every sentence should change something on screen.
- History, places, buildings, inventions: SHOW the place. Compose the building from K.art primitives in a
  K.world, recognisable (the right dome, arches, minarets, towers, materials and colours), and tour it with
  K.camera as the narration names its parts (zoom to the dome when the dome is mentioned, pan to the minarets,
  pull back for the whole); pins/labels for named parts; people for scale; a timeline for dates. Mark drawings
  of real places with K.art.label("Illustrative reconstruction"). Never invent facts, dates or quotes that the
  narration does not state.
- On-screen words are short: keywords, numbers, formulas, labels, in Roman letters (Hinglish or English); the
  caption bar already shows the full sentence, so never repeat it as a paragraph.
- Use only the kit API and plain DOM/SVG inside kit containers. Keep everything inside the main region (never
  under the caption bar or the header). Time everything with K.S(scene, sentence) / K.E / K.findWord, never
  hard-coded seconds, so it stays in sync; nothing may outlive its scene unless it is meant to. The title card
  hides everything before K.S(0, 0), so start there. Deterministic only: no timers, no Date, no unseeded random.
- Split the space with K.stack / K.row / K.pair rather than absolute guesses, and size for the ratio
  (K.portrait / K.landscape): in 9:16 the main region is tall and narrow, so stack things and keep them big.
- TeX inside JS strings needs double backslashes ("\\\\frac{{a}}{{b}}", "\\\\sqrt{{2}}").

{kit_doc}

{chr(10).join(examples)}
"""


def _user_prompt(t: dict, vdir: Path) -> str:
    lines = [f"Video: {t['width']}x{t['height']} ({t['ratio']}), {t['duration']:.1f} s, title: {t['title'] or '(none)'}",
             "Narration (scene i, sentence j: start-end seconds: text):"]
    for sc in t["scenes"]:
        lines.append(f"\nScene {sc['index']}" + (f" — heading: {sc['heading']}" if sc.get("heading") else ""))
        for j, se in enumerate(sc["sentences"]):
            lines.append(f"  S({sc['index']},{j}) {se['start']:.2f}-{se['end']:.2f}: {se['text']}")
    return "\n".join(lines) + f"""

Working folder: {vdir.as_posix()} (index.html, kit.js, kit.css, timing.js are there already; do not edit them).

Do this:
1. Plan the visuals scene by scene (what appears on which sentence). Then write scene.js with the Write tool.
2. Run `./check` (Bash). It renders stills of your page late in every sentence, prints page errors and gives an
   overview image of all stills (sheet.png). Read the sheet (and single stills where needed) and LOOK: is every
   sentence explained by a visual? anything overlapping, cut off, too small, under the caption bar, empty
   for a long time, unreadable? does a building look like the real one?
3. Fix with Edit and run ./check again. At most 3 rounds of checking. Stop when it looks good and has no errors.
Finish with one short line: DONE and a summary of the visuals."""


def _run_claude(vdir: Path, prompt: str, system: str, data: dict, on_log: Callable[[str], None],
                on_progress: Callable[[float], None], register: Callable[[subprocess.Popen], None],
                log_path: Path, timeout_s: float = 1200) -> dict:
    exe = claude_exe(data)
    if not exe:
        raise VisualsError("The claude CLI was not found. Install Claude Code or set its path in Settings.")
    (vdir / "system_prompt.md").write_text(system, encoding="utf-8")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--strict-mcp-config", "--permission-mode", "dontAsk",
           "--tools", "Read,Write,Edit,Bash,Glob",
           "--allowedTools", "Read", "Write", "Edit", "Glob", "Bash(./check:*)", "Bash(bash ./check:*)",
           # a file, not an argument: the kit reference + examples are far past Windows' 32K command line
           "--append-system-prompt-file", str(vdir / "system_prompt.md")]
    model = (data.get("claude_model") or "").strip()
    if model:
        cmd += ["--model", model]
    env = {**os.environ, "PYTHONUTF8": "1"}
    if data.get("claude_config_dir"):
        env["CLAUDE_CONFIG_DIR"] = data["claude_config_dir"]
    t0 = time.time()
    with open(log_path, "a", encoding="utf-8") as lf:
        proc = subprocess.Popen(cmd, cwd=str(vdir), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                creationflags=_NO_WINDOW)
        register(proc)
        proc.stdin.write(prompt)
        proc.stdin.close()
        result, checks, wrote = {}, 0, False
        for line in proc.stdout:
            lf.write(line)
            if time.time() - t0 > timeout_s:
                proc.kill()
                raise VisualsError("Claude took too long writing the visuals.")
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "assistant":
                for part in ev.get("message", {}).get("content", []):
                    if part.get("type") != "tool_use":
                        continue
                    name, inp = part.get("name"), part.get("input") or {}
                    if name == "Write":
                        wrote = True
                        on_log("Claude is writing the scene (scene.js)")
                        on_progress(0.45)
                    elif name == "Edit":
                        on_log("Claude is fixing the scene")
                    elif name == "Bash":
                        checks += 1
                        on_log(f"Claude is checking its frames (round {checks})")
                        on_progress(min(0.95, 0.5 + 0.15 * checks))
                    elif name == "Read" and str(inp.get("file_path", "")).endswith(".png"):
                        on_log("Claude is looking at " + Path(inp["file_path"]).name)
            elif ev.get("type") == "result":
                result = ev
        code = proc.wait()
    if code != 0 and not result:
        raise VisualsError(f"Claude stopped (exit {code}); see job.log.")
    if result.get("is_error"):
        raise VisualsError("Claude reported an error: " + str(result.get("result", ""))[:300])
    if not wrote and not (vdir / "scene.js").exists():
        raise VisualsError("Claude did not write scene.js.")
    on_log(f"Claude finished in {time.time() - t0:.0f} s: {str(result.get('result', '')).strip()[:200]}")
    return result


def build(job_dir: Path, plan: dict, form: dict, title: str, *, on_log: Callable[[str], None],
          on_progress: Callable[[float], None], register: Callable[[subprocess.Popen], None]) -> Path:
    """Make <job>/visuals/ with a checked scene.js; returns index.html. Raises VisualsError (the caller falls back
    to the built-in styles)."""
    data = settings.load()
    vdir = job_dir / "visuals"
    index = prepare(vdir, plan, form, title)
    key = cache_key(plan, form, title)
    cached = CACHE / f"{key}.js"
    if cached.exists():
        shutil.copyfile(cached, vdir / "scene.js")
        on_log("Visuals reused from the cache (same script, timing and format)")
        on_progress(0.9)
    else:
        t = timing(plan, form, title)
        _run_claude(vdir, _user_prompt(t, vdir), _system_prompt(), data, on_log, on_progress, register,
                    job_dir / "job.log")
    res = check(vdir)
    if res["errors"] and not cached.exists():
        on_log("The page still has errors; asking Claude to fix them: " + "; ".join(res["errors"][:3]))
        fix = (_user_prompt(timing(plan, form, title), vdir) + "\n\nscene.js exists already but the page has errors:\n"
               + "\n".join(res["errors"][:10]) + "\nFix scene.js (Edit), run ./check, and stop when there are no errors.")
        _run_claude(vdir, fix, _system_prompt(), data, on_log, on_progress, register, job_dir / "job.log")
        res = check(vdir)
    if res["errors"]:
        raise VisualsError("The AI scene page has errors: " + "; ".join(res["errors"][:3]))
    CACHE.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(vdir / "scene.js", cached)
    on_progress(1.0)
    return index


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) >= 2 and argv[0] == "check":
        vdir = Path(argv[1])
        times = [float(x) for x in argv[2].split(",")] if len(argv) > 2 and argv[2].strip() else None
        print(_report(check(vdir, times)))
        return 0
    print("usage: python -m studio.visuals check <visuals dir> [T1,T2,...]")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
