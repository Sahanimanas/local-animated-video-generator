# Video Studio (+ the documentary engine)

**Video Studio** (`studio/`, the app `run.bat` starts) turns a **plain script** into a narrated, animated
video in the chosen aspect ratio (9:16, 16:9, 1:1, 4:5), voiced by Sarvam Bulbul (cloud) or a local model
(Kokoro, Indic Parler-TTS, Indic-TTS), with a live time estimate. A web UI (light/dark) inside a PySide6
QtWebEngine window. User guide: [`docs/STUDIO.md`](docs/STUDIO.md). It replaced the old JSON-script
PySide6 editor (removed 2026-12-09).

The repo also holds the **documentary engine** CLI (Blender 3D scenes, Manim, FFmpeg assembly), driven
by JSON scripts: plan and phases in [`docs/ROADMAP.md`](docs/ROADMAP.md).

Where the last session stopped (read it, then check `git status` and `git log`):

@.claude/session-checkpoint.md

## Layout

| Folder | What |
|---|---|
| `studio/` | **Video Studio**: `script.py` (plain text -> scenes), `tts/` (Sarvam over stdlib HTTP; local engines as child processes), `audio.py` + `timeline.py` (caption timing from the voice), `eta.py` (estimates learnt in `%LOCALAPPDATA%\VideoStudio\stats.json`), `jobs.py` (queue), `render/` (QPainter frames painted by parallel processes, NVENC/x264 segments joined, narration added; styles kinetic, slides, minimal; GPU use and timings in docs/STUDIO.md), `visuals.py` (AI scenes: the video is cut into chapters that several `claude` CLI agents draw at once as web pages with the kit in `scenes/`, each checking its own stills), `render/browser.py` (headless Edge recorder over CDP), `send.py` (hand a script or a writer brief to the open window), Script Writer: `sources.py` (YouTube via yt-dlp / Whisper, web, files, classroom-talk prefilter), `writer.py` (Claude writes + tunes, contract `WRITER_CONTRACT.md`), `ttslint.py` (pronunciation check per voice), `server.py` (127.0.0.1 JSON API), `web/` (the UI), `__main__.py` (window or `--browser`) |
| `app/core/` | standard library only, used by the documentary pipeline: script model and validation, `sources.py`, narration bookkeeping, progress |
| `runner/` | runs in the engine Python: `app_scene.py` (single-scene render), `doc_scene.py` (documentary spans), `narrate.py`, `doctor_check.py` |
| `engine/` | the video engine, **copied unchanged** from `skolar-platform/design/ai-tutor/video` by `scripts/sync-engine.ps1`. Never edit it here: subclass or wrap it in `runner/` |
| `pipeline/` | documentary build: `timeline.py` (frames from the narration), `plan.py` (jobs, clip cache), `build.py`, `tools.py`; `python -m pipeline` |
| `compose/` | FFmpeg commands, the narration track, subtitles |
| `backends/blender/` | runs inside Blender: `render_shot.py`, `lib/` (cameras, effects, stage, util), `templates/<name>/` (`template.json` + `build.py`) |

## Running

- Video Studio: `run.bat` (window) or `.venv-app\Scripts\python -m studio --browser`. Settings (incl. the
  Sarvam API key) live in `%LOCALAPPDATA%\VideoStudio\settings.json`, never in the repo. Local voices use the
  reel pipeline's speech engine (`..\insta reel\_pipeline\speech_engine`, each model in its own venv);
  English Kokoro voices use the engine Python.
- Two Pythons: `.venv-app` (PySide6: the Studio window and its renderer) and the engine Python named in
  `.engine-python` (manim, kokoro, torch; today `skolar-platform/design/ai-tutor/video/.venv`).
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
