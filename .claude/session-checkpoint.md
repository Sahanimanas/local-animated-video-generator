# Session checkpoint, 2026-12-01 (second session)

## Task

Phase 1 of `docs/ROADMAP.md` is done: a script mixing Manim and Blender segments builds into one MP4.
Next is Phase 2 (reusable 3D templates), once the open README item below is settled.

## How we got here (decisions that are not in the code)

- The user asked to extend this app into a historical and scientific documentary engine. Their priority
  order: Blender automation, reusable 3D historical templates, Manim and flowcharts, optional ComfyUI,
  the existing Kokoro narration, then automated sync and FFmpeg rendering. Plan approved as written in
  docs/ROADMAP.md. Code lives in this repo; `engine/` stays an unchanged copy.
- Hardware verdict (measured): Kokoro, Manim and EEVEE are fine; Cycles only for hero shots; ComfyUI
  limited to SD 1.5; no Flux or AI video on 4 GB. EEVEE benchmark is in the roadmap's "target machine"
  section: 0.20 s/frame preview, 0.60 at 720p, 1.64 at 1080p (simple turntable scene).
- Every segment renders as a silent clip of exactly its timeline frames; FFmpeg concatenates them and
  lays one narration WAV under them. Manim captions, header and logo are off in documentary mode.
- Blender 4.5.10 LTS and FFmpeg 9.1 were installed by the user with winget; blender.exe is set to High
  performance (registry `HKCU\Software\Microsoft\DirectX\UserGpuPreferences`).
- Label defaults in `backends/blender/lib/effects.py` were raised after looking at frames: size 0.24 and
  lift 0.18 times the target radius (0.16 and 0.35 were tiny and at the frame edge).

## Done (committed)

- 84a04ed timeline, plan, tools, compose/ffmpeg; 15b3bf6 Manim spans; f3644d4 roadmap
- 8e05277 Blender backend (render_shot, lib, artifact_turntable): worked on 4.5 at the first run
- 8d6f0ee `python -m pipeline build` (+ fix: clip cache creates its folder up front)
- d05c7ea `app/core/sources.py` script checks
- 157904d doctor checks: Blender, FFmpeg, ffprobe, free disk, NVIDIA GPU, High performance, Cycles devices
- 3ab9097 roadmap: Phase 1 ticked with hashes, benchmark table

Verified: demo build gives clips of 124, 177, 194, 127 frames for the same on the timeline; 622 video
frames, audio the same length; label pops in on cue 1 (frame 67) of the Blender shot.

## Not mine, left alone

During the session someone else rewrote `README.md` (uncommitted, now a proposal-style "Historical &
Scientific Explainer Video Engine" document) and added `AGENTS.md` and `.claude/skills/`. Not touched,
not committed. Ask the user whether that rewrite is theirs and meant to replace the app README.

## Next step

1. Settle the README with the user; then put the benchmark table in it (the last open Phase 1 item).
2. Phase 2 in docs/ROADMAP.md: `ancient_city`, then `tabletop_map` templates.
