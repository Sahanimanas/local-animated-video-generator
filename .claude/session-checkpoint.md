# Session checkpoint, 2026-12-01

## Task

Phase 1 of `docs/ROADMAP.md`: Blender automation, the narration timeline and a minimal FFmpeg
compose, so a script mixing Manim and Blender segments builds into one MP4.

## How we got here (decisions that are not in the code)

- The user asked whether the Chapter 4 video pipeline (skolar-platform `design/ai-tutor/video`: Kokoro +
  Manim, scripts written by Claude) could serve any project, then asked to extend this app into a
  historical and scientific documentary engine. Their priority order: Blender automation, reusable 3D
  historical templates, Manim and flowcharts, optional ComfyUI, the existing Kokoro narration, then
  automated sync and FFmpeg rendering. The plan was approved as written in docs/ROADMAP.md.
- Code for the documentary engine lives in this repo; `engine/` stays an unchanged copy.
- Hardware verdict (measured): Kokoro, Manim and EEVEE are fine; Cycles only for hero shots; ComfyUI
  limited to SD 1.5 (SDXL only with --lowvram); no Flux or AI video on 4 GB. AI visuals are stills given
  motion (Ken Burns or depth parallax).
- Every segment renders as a silent clip of exactly its timeline frames; FFmpeg concatenates them and
  lays one narration WAV under them (sample-exact). Manim captions, header and logo are off in documentary
  mode: the composer will draw them for every clip alike (SRT now, burned-in captions in Phase 6).
- Consecutive Manim segments joined by `"keep": true` render as one span; otherwise one clip per segment,
  so the cache re-renders only what changed. Clips are named by segment id, not position.
- Blender writes a PNG sequence with `use_overwrite = False`, so a stopped render resumes; empty
  placeholder PNGs are deleted before a rerun.

## Done (committed)

- 84a04ed: `pipeline/timeline.py`, `plan.py`, `tools.py`, `compose/ffmpeg.py`, `tests/test_pipeline.py`
- 15b3bf6: `runner/doc_scene.py`. Verified: narrated demo spans rendered 124, 194 and 127 frames for 124,
  194 and 127 on the timeline, with no caption box.
- f3644d4: `docs/ROADMAP.md` and the README link

## Written, not committed (waits on Blender and FFmpeg)

- `backends/blender/` (render_shot.py, lib/, templates/artifact_turntable/): never run yet
- `pipeline/build.py`, `pipeline/__main__.py` (`timeline`, `plan` and `tools` commands already work)
- `app/core/sources.py`, the `app/core/scriptmodel.py` hook, `tests/test_sources.py`: tests pass, held
  back because they read the Blender template catalogue

## Blocker

Blender and FFmpeg are not installed. The `winget install` was refused by the auto-mode permission
check; do not try to get round it. The user installs them, or approves the command when asked:
`winget install --id BlenderFoundation.Blender.LTS.4.5 -e` and `winget install --id Gyan.FFmpeg -e`.
Then set blender.exe to High performance in Windows Graphics settings.

## Next step

1. `python -m pipeline tools` (engine Python) finds blender, ffmpeg and ffprobe.
2. `python -m pipeline build tests/_work/doc/demo --no-narrate` (the demo is narrated already; recreate it
   from `doc_script()` if `tests/_work` was cleared). Fix what the first real Blender run shows: lib/ is
   untested against Blender 4.5's API (EEVEE engine name, keyframes on modifiers, `Action` slots).
3. Look at frames of the Blender clip; check the label and highlight land on their sentences.
4. Add the Blender, FFmpeg and GPU checks to `runner/doctor_check.py`; benchmark EEVEE s/frame at 720p and
   1080p on the GTX 1650 and put it in the README.
5. Commit the held files in reviewed pieces; tick Phase 1 in docs/ROADMAP.md with the hashes.
