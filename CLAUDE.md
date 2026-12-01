# Animated Video Generator

A Windows desktop app (PySide6) that makes narrated, animated videos offline: a JSON script,
narrated by Kokoro and drawn by Manim. It is being grown into a **documentary engine** (Blender 3D
scenes, Manim flowcharts, optional ComfyUI stills, FFmpeg assembly). The plan, the phases and what is
done are in [`docs/ROADMAP.md`](docs/ROADMAP.md): read it before starting work.

Where the last session stopped (read it, then check `git status` and `git log`):

@.claude/session-checkpoint.md

## Layout

| Folder | What |
|---|---|
| `app/core/` | standard library only: script model and validation, `sources.py` (documentary segment checks), narration bookkeeping, progress |
| `app/ui/` | PySide6 window; every heavy job is a QProcess on the engine Python |
| `runner/` | runs in the engine Python: `app_scene.py` (single-scene render), `doc_scene.py` (documentary spans), `narrate.py`, `doctor_check.py` |
| `engine/` | the video engine, **copied unchanged** from `skolar-platform/design/ai-tutor/video` by `scripts/sync-engine.ps1`. Never edit it here: subclass or wrap it in `runner/` |
| `pipeline/` | documentary build: `timeline.py` (frames from the narration), `plan.py` (jobs, clip cache), `build.py`, `tools.py`; `python -m pipeline` |
| `compose/` | FFmpeg commands, the narration track, subtitles |
| `backends/blender/` | runs inside Blender: `render_shot.py`, `lib/` (cameras, effects, stage, util), `templates/<name>/` (`template.json` + `build.py`) |

## Running

- Two Pythons: `.venv-app` (the window, PySide6) and the engine Python named in `.engine-python`
  (manim, kokoro, torch; today `skolar-platform/design/ai-tutor/video/.venv`).
- Unit tests, no engine needed: `.venv-app\Scripts\python -m unittest discover -s tests -p "test_*.py"`
- Pipeline (engine Python, from this folder): `python -m pipeline tools | timeline | plan | build <project> [--quality preview|720p|1080p]`
- A demo documentary project is made under `tests/_work/doc/demo` (ignored by git) from `tests/test_pipeline.py: doc_script()`.

## Rules

- One commit per change, tested first, staging explicit paths (never `git add -A`). After each piece
  of work, tick it in `docs/ROADMAP.md` with its commit hash. No remote yet: never push without asking.
- The target PC: Ryzen 5 5600H, 16 GB RAM, GTX 1650 with 4 GB (plus a Radeon iGPU). One GPU job at a
  time (Blender or ComfyUI, never both); EEVEE by default, Cycles only for short shots; SD 1.5 class
  models only. Blender must run on the NVIDIA GPU (Windows Graphics settings: High performance).
- Documentary timing: the narration is the clock. Every clip renders exactly the frames
  `pipeline/timeline.py` gives it; Manim renders with `--disable_caching` so `renderer.time` counts
  frames written.
- Before ending a session, run `/handoff` to update `.claude/session-checkpoint.md`; start with `/resume`.
