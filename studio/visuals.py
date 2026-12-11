"""AI scenes: Claude Code on this PC writes the video's visuals as a web page, timed to the narration.

    jobs.py (Manager._pipeline) -> draw_chapter(...) for each chapter, as soon as its scenes are voiced
        the video is cut into chapters of whole scenes (plan_chapters): free-form, 10-30 sentences each
        (chapters()); templates, about 5 minutes of narration each (chapters_by_seconds()). Several Claude
        agents draw at once (Settings > "Claude agents at once"); a short video is one chapter
        visuals/chNN/  index.html (template) + kit.js/kit.css/templates.js + timing.js + chapter.json + scene.js
                       timing.js holds the scenes timed so far while drawing (plus an outline of the rest) and the
                       WHOLE video's timing before recording (write_timing), so captions, progress bar and
                       background match across pages
        mode "free" (short videos): claude -p (headless), working in its chapter folder, allowed only to read/write
        files there and to run ./check, which renders stills of its own chapter so it can look at them and fix
        what is wrong; then the app checks the page itself; one repair round if it still has errors
        mode "templates" (videos >= Settings > template_minutes, or chosen): Claude fills in tested scene
        templates as JSON in one turn, no tools and no checking rounds (studio/templates.py); the app turns it into
        scene.js and checks the page once
        a chapter Claude could not draw gets plain heading cards (fallback_scene / use_fallback) so one failure
        does not cost the whole video; the recorder switches page at each chapter's first sentence
        (plan["pages"], studio/scenes/CONTRACT.md)
    python -m studio.visuals check <chapter dir> [T1,T2,...]   the ./check Claude runs (stills + errors + sheet)

Each chapter's scene.js is cached by (its scenes' timing, ratio, palette, title, chapter, kit/templates version,
mode, model), so the same video in another encoder, after a crash or with a later scene changed costs no Claude
time for the chapters that did not change. The contract between the page, the kit and the recorder is
studio/scenes/CONTRACT.md; the kit API Claude is given is studio/scenes/KIT.md (templates: TEMPLATES.md).
"""
from __future__ import annotations

import hashlib
import json
import math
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
CHAPTER_MIN, CHAPTER_MAX = 10, 30  # sentences per chapter (a chapter is whole scenes)
CHAPTER_SECONDS = 300.0  # template mode: about 5 minutes of narration a chapter
AMBIENT_FPS = 12  # AI pages: the presenter's idle motion steps at this rate, so still frames repeat exactly


class VisualsError(RuntimeError):
    pass


# ---------------------------------------------------------------------- chapters
def chapters(counts: list[int], parallel: int) -> list[tuple[int, int]]:
    """Cut the scenes (their sentence counts) into contiguous chapters [a, b) of whole scenes for `parallel`
    Claude agents. As many chapters as agents while each keeps >= CHAPTER_MIN sentences (a short video stays
    one page, so its look is one agent's), but never more than CHAPTER_MAX sentences in one (a long video gets
    more chapters than agents; they queue). Sizes are balanced by sentence count."""
    n_sc, total = len(counts), sum(counts)
    if n_sc == 0:
        return []
    n = max(math.ceil(total / CHAPTER_MAX), min(max(1, int(parallel)), total // CHAPTER_MIN))
    return _cut(counts, n)


def _cut(weights: list[float], n: int) -> list[tuple[int, int]]:
    """Cut the scenes into n contiguous runs [a, b) of balanced total weight (at least one scene each)."""
    n_sc, total = len(weights), sum(weights)
    n = max(1, min(int(n), n_sc))
    cum = [0.0]
    for c in weights:
        cum.append(cum[-1] + c)
    cuts = [0]
    for k in range(1, n):
        lo, hi = cuts[-1] + 1, n_sc - (n - k)
        if lo > hi:
            break
        target = total * k / n
        cuts.append(min(range(lo, hi + 1), key=lambda i: abs(cum[i] - target)))
    cuts.append(n_sc)
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def chapters_by_seconds(seconds: list[float], target: float = CHAPTER_SECONDS) -> list[tuple[int, int]]:
    """Template mode: chapters of about `target` seconds of narration each (whole scenes)."""
    if not seconds:
        return []
    return _cut(seconds, max(1, round(sum(seconds) / target)))


def mode_for(visuals: str, audio_seconds: float, data: dict | None = None) -> str:
    """How AI scenes are drawn: "templates" (Claude fills in tested scene templates, one turn, no checking rounds)
    for the "templates" choice or a video at least Settings > template_minutes long; else "free" (Claude writes the
    page and checks its stills)."""
    if visuals == "templates":
        return "templates"
    mins = settings.template_minutes(data)
    return "templates" if mins and audio_seconds >= mins * 60 else "free"


def plan_chapters(mode: str, counts: list[int], seconds: list[float], parallel: int) -> list[tuple[int, int]]:
    """The chapters a job draws (and records) one by one; the estimate and the run use this same cut."""
    return chapters_by_seconds(seconds) if mode == "templates" else chapters(counts, parallel)


def chapter_info(t: dict, chs: list[tuple[int, int]], k: int) -> dict:
    """A chapter's facts. `t` may hold the scenes only up to this chapter's last (the rest not voiced yet)."""
    a, b = chs[k]
    sc = t["scenes"]
    if b < len(sc):
        end = sc[b]["start"]
    elif b < chs[-1][1]:  # the next scene is not timed yet: it starts after this one's gap
        from .timeline import SCENE_GAP_S

        end = round(sc[b - 1]["end"] + SCENE_GAP_S, 3)
    else:
        end = t["duration"]
    return {"index": k + 1, "of": len(chs), "first": a, "last": b - 1,
            "start": 0.0 if k == 0 else sc[a]["start"], "end": end,
            "sentences": sum(len(s["sentences"]) for s in sc[a:b])}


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
    """window.TIMING for the pages. While the video is still being voiced, `plan` may be partial: scenes only up
    to the chapter being drawn, a provisional duration and an "outline" of every scene (one line each); the
    pages get the full timing before they are recorded (write_timing)."""
    header = form.get("header") or (title.split(":")[0].strip() if title else "")
    t = {
        "width": plan["width"], "height": plan["height"], "fps": plan["fps"], "duration": plan["duration"],
        "ratio": form["ratio"], "title": title, "title_end": plan.get("title_end", 0.0), "header": header,
        "handle": form.get("handle", ""), "palette": form.get("scene_palette") or "night",
        "scenes": plan["scenes"],
    }
    for k in ("ambient_fps", "outline"):
        if plan.get(k):
            t[k] = plan[k]
    return t


def write_timing(vdir: Path, t: dict) -> None:
    tmp = vdir / "timing.js.tmp"
    tmp.write_text("window.TIMING = " + json.dumps(t, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    for attempt in range(20):  # a browser or Claude's ./check may be reading the old one for a moment
        try:
            tmp.replace(vdir / "timing.js")
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)


def prepare(vdir: Path, plan: dict, form: dict, title: str, chapter: dict | None = None) -> Path:
    vdir.mkdir(parents=True, exist_ok=True)
    if chapter:
        (vdir / "chapter.json").write_text(json.dumps(chapter), encoding="utf-8")
    for name in ("kit.js", "kit.css", "templates.js"):
        if (KIT / name).exists():
            shutil.copyfile(KIT / name, vdir / name)
    shutil.copyfile(KIT / "template.html", vdir / "index.html")
    write_timing(vdir, timing(plan, form, title))
    py = settings.app_python().replace("\\", "/")
    root = str(Path(__file__).resolve().parent.parent).replace("\\", "/")
    # ./check for Claude (Git Bash on Windows): stills of the page + its errors
    (vdir / "check").write_text(
        "#!/usr/bin/env bash\n"
        f'cd "{root}" && "{py}" -m studio.visuals check "{vdir.as_posix()}" "$@"\n', encoding="utf-8", newline="\n")
    return vdir / "index.html"


def cache_key(plan: dict, form: dict, title: str, chapter: dict | None = None, mode: str = "free",
              model: str = "") -> str:
    """A chapter's scene.js depends on the look (size, ratio, title, header...) and on its OWN scenes' timing only,
    so it is reused even when the rest of the video (or its total length) changes."""
    t = timing(plan, form, title)
    first, last = (chapter["first"], chapter["last"]) if chapter else (0, len(t["scenes"]) - 1)
    key = {k: t.get(k) for k in ("width", "height", "fps", "ratio", "title", "title_end", "header", "handle", "palette")}
    key["scenes"] = t["scenes"][first:last + 1]
    h = hashlib.sha256()
    h.update(json.dumps(key, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    if chapter and chapter["of"] > 1:
        h.update(f"chapter {chapter['first']}-{chapter['last']} of {chapter['of']}".encode())
    h.update(kit_version().encode())
    if mode == "templates":
        from . import templates

        h.update(b"templates " + templates.version().encode())
    h.update((model or form.get("claude_model") or "").encode())
    return h.hexdigest()[:24]


# ---------------------------------------------------------------------- checking a page
def default_times(t: dict, chapter: dict | None = None) -> list[float]:
    times = []
    first, last = (chapter["first"], chapter["last"]) if chapter else (0, len(t["scenes"]) - 1)
    if t.get("title") and t.get("title_end", 0) > 0.5 and first == 0:
        times.append(round(t["title_end"] * 0.6, 2))
    for sc in t["scenes"][first:last + 1]:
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
    chapter = None
    if (vdir / "chapter.json").exists():
        chapter = json.loads((vdir / "chapter.json").read_text(encoding="utf-8"))
    times = times or default_times(t, chapter)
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


def _user_prompt(t: dict, vdir: Path, chapter: dict | None = None) -> str:
    lines = [f"Video: {t['width']}x{t['height']} ({t['ratio']}), {t['duration']:.1f} s, title: {t['title'] or '(none)'}"]
    first, last = 0, len(t["scenes"]) - 1
    if chapter and chapter["of"] > 1:
        first, last = chapter["first"], chapter["last"]
        lines += ["", f"""This video is drawn by {chapter['of']} Claude agents at the same time, one chapter each. You draw
CHAPTER {chapter['index']} OF {chapter['of']}: scenes {first} to {last} ({chapter['start']:.2f}-{chapter['end']:.2f} s). Only that
time range is recorded from your page; the other chapters' pages cover the rest with the same kit, background,
header and captions, so the cut between chapters is invisible. Draw ONLY your scenes, using their real scene
indices (K.S({first}, 0) is your first sentence). Your first scene starts on an empty stage: build everything it
needs. Keep the kit's standard look so the chapters match (maths and science: the presenter and chalkboard from
K.split(); places: a K.world in the same illustration style). Do not end with a recap of the whole video unless
your last scene says one."""]
        all_headings = [f"{i}: {line}" for i, line in enumerate(t["outline"])] if t.get("outline") else \
            [f"{sc['index']}: {sc.get('heading') or sc['sentences'][0]['text'][:70]}" for sc in t["scenes"]]
        lines += ["", "The whole video, scene by scene (for context; other agents draw the other scenes):"]
        lines += [("  > " if first <= i <= last else "    ") + h for i, h in enumerate(all_headings)]
    lines += ["", "Narration you draw (scene i, sentence j: start-end seconds: text):"]
    for sc in t["scenes"][first:last + 1]:
        lines.append(f"\nScene {sc['index']}" + (f" — heading: {sc['heading']}" if sc.get("heading") else ""))
        for j, se in enumerate(sc["sentences"]):
            lines.append(f"  S({sc['index']},{j}) {se['start']:.2f}-{se['end']:.2f}: {se['text']}")
    return "\n".join(lines) + f"""

Working folder: {vdir.as_posix()} (index.html, kit.js, kit.css, timing.js are there already; do not edit them).

Do this:
1. Plan the visuals scene by scene (what appears on which sentence). Then write scene.js with the Write tool.
2. Run `./check` (Bash). It renders stills of your page late in every sentence you draw, prints page errors and gives an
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


def fallback_scene(t: dict, chapter: dict) -> str:
    """A plain scene.js for a chapter Claude could not draw: each scene's heading (or its first words) as a card."""
    cards = []
    for sc in t["scenes"][chapter["first"]:chapter["last"] + 1]:
        text = (sc.get("heading") or " ".join(sc["sentences"][0]["text"].split()[:8])).replace("$", "")
        cards.append([sc["index"], text])
    return ("// Written by Video Studio: Claude could not draw this chapter, so it shows each scene's heading.\n"
            f"for (const [i, text] of {json.dumps(cards, ensure_ascii=False)}) {{\n"
            "  K.heading(text, { at: K.S(i, 0), box: K.layout.main, size: K.portrait ? 64 : 72 });\n}\n")


def chapter_dir(vdir: Path, k: int) -> Path:
    return vdir / f"ch{k + 1:02d}"


def draw_chapter(vdir: Path, plan: dict, form: dict, title: str, chs: list, k: int, data: dict, *, mode: str,
                 system: str, on_log: Callable[[str], None], register: Callable[[subprocess.Popen], None],
                 cancelled: Callable[[], bool]) -> dict:
    """Draw and check chapter k's page in vdir/chNN/. `plan` needs the scenes only up to this chapter's last (the
    pipeline in jobs.py starts a chapter as soon as its voice is done). mode "free": Claude writes scene.js and
    checks its own stills (one repair round if the page still has errors); "templates": Claude fills in the
    scene templates in one turn (studio/templates.py) and the app checks the page once. Never raises for
    Claude's failures: those get fallback_scene(). Returns {"index", "start", "sentences", "seconds", "cached",
    "fallback"}."""
    t = timing(plan, form, title)
    chap = chapter_info(t, chs, k)
    cdir = chapter_dir(vdir, k)
    index = prepare(cdir, plan, form, title, chap)
    tag = f"[{chap['index']}/{chap['of']}] " if chap["of"] > 1 else ""
    log = lambda text: on_log(tag + text)  # noqa: E731
    out = {"index": str(index), "start": chap["start"], "sentences": chap["sentences"], "seconds": 0.0,
           "cached": False, "fallback": False, "mode": mode}
    cached = CACHE / f"{cache_key(plan, form, title, chap, mode, data.get('claude_model') or '')}.js"
    if cached.exists():
        shutil.copyfile(cached, cdir / "scene.js")
        log("Visuals reused from the cache (same script, timing and format)")
        out["cached"] = True
        return out
    if cancelled():
        raise VisualsError("cancelled")
    t0 = time.time()
    res = {"errors": ["Claude did not finish"]}
    try:
        if mode == "templates":
            from . import templates

            log("Claude is filling in the scene templates")
            r = templates.draw_chapter(cdir, t, chap, data, on_log=log, register=register,
                                       timeout_s=max(300.0, 120.0 + 6.0 * chap["sentences"]))
            for w in (r.get("warnings") or [])[:5]:
                log("Template note: " + str(w)[:200])
            res = check(cdir)  # one look by the app; no checking rounds for Claude
        else:
            timeout = max(900.0, 300.0 + 25.0 * chap["sentences"])
            prompt = _user_prompt(t, cdir, chap)
            _run_claude(cdir, prompt, system, data, log, lambda f: None, register, cdir / "claude.log", timeout)
            res = check(cdir)
            if res["errors"] and not cancelled():
                log("The page still has errors; asking Claude to fix them: " + "; ".join(res["errors"][:3]))
                fix = (prompt + "\n\nscene.js exists already but the page has errors:\n" + "\n".join(res["errors"][:10])
                       + "\nFix scene.js (Edit), run ./check, and stop when there are no errors.")
                _run_claude(cdir, fix, system, data, log, lambda f: None, register, cdir / "claude.log", timeout)
                res = check(cdir)
    except VisualsError as e:
        if cancelled():
            raise
        res = {"errors": [str(e)]}
    out["seconds"] = time.time() - t0
    if not res["errors"]:
        CACHE.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cdir / "scene.js", cached)
        log(f"Chapter drawn in {out['seconds']:.0f} s")
        return out
    if cancelled():
        raise VisualsError("cancelled")
    log("Claude could not draw this chapter (" + "; ".join(res["errors"][:2])[:300] + "); it shows the headings instead")
    use_fallback(cdir)
    out["fallback"] = True
    return out


def use_fallback(cdir: Path) -> None:
    """Replace a chapter page's scene.js with plain heading cards, and make sure that page works."""
    tjs = (cdir / "timing.js").read_text(encoding="utf-8")
    t = json.loads(tjs[tjs.index("=") + 1:].rstrip().rstrip(";"))
    chap = json.loads((cdir / "chapter.json").read_text(encoding="utf-8"))
    (cdir / "scene.js").write_text(fallback_scene(t, chap), encoding="utf-8")
    res = check(cdir)
    if res["errors"]:
        raise VisualsError("The fallback page has errors too: " + "; ".join(res["errors"][:3]))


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
