# Roadmap: a documentary video engine

The plan for growing this app from Manim explainers into historical and scientific documentaries:
Blender 3D scenes, Manim diagrams and flowcharts, optional ComfyUI stills, Kokoro narration, all
timed to the narration and put together by FFmpeg. Approved 2026-12-01. Keep the status below up to
date as work lands, naming the commit that finished each item.

## Status

| Phase | State |
|---|---|
| 1. Blender automation, timeline, minimal compose | **Done** (2026-12-01), but for the README benchmark copy |
| 2. Reusable 3D templates | Not started |
| 3. Manim and flowchart pieces | Span rendering done (as part of Phase 1); new pieces not started |
| 4. ComfyUI | Not started |
| 5. Kokoro additions | Not started |
| 6. Sync and FFmpeg, complete | Not started |
| 7. App UI | Not started |

Phase 1 in detail:

- [x] Frame timeline from the narration (`pipeline/timeline.py`), no drift over long videos (84a04ed)
- [x] Jobs per source with a content-hash clip cache (`pipeline/plan.py`) (84a04ed)
- [x] FFmpeg command builders, narration track, SRT (`compose/ffmpeg.py`): unit-tested, not yet run
      against FFmpeg (84a04ed)
- [x] Manim spans that end each segment on its timeline frame (`runner/doc_scene.py`): 124, 194 and 127
      frames rendered for 124, 194 and 127 on the timeline (15b3bf6)
- [x] Blender 4.5.10 LTS and FFmpeg 9.1 installed (winget); `python -m pipeline tools` finds them
- [x] Blender shot runner, cameras, events and `artifact_turntable` (`backends/blender/`): 177 frames for
      177 on the timeline, the label on its cue; worked on Blender 4.5 at the first run (8e05277)
- [x] Script checks for `source`, `scene`, `image`, `clip`, `hold`, `fps`, `mode` (`app/core/sources.py`)
      (d05c7ea)
- [x] `python -m pipeline build` end to end on the demo project (`pipeline/build.py`, `pipeline/__main__.py`):
      622 frames from clips of 124, 177, 194 and 127, narration the same length; FFmpeg builders now run for real (8d6f0ee)
- [x] Setup checks for Blender, FFmpeg, free disk and the GPU (`runner/doctor_check.py`) (157904d)
- [x] EEVEE seconds per frame on the GTX 1650: measured, in "The target machine" below
- [ ] The same benchmark in the README (waits on the README rewrite in progress)

## Context

`C:\Users\HP\Desktop\brainwave\local-animated-video-generator` (git, branch `main`, **no remote**) is a
PySide6 Windows app over the Manim + Kokoro engine copied from
`skolar-platform/design/ai-tutor/video`. Today it does one thing: a JSON script of narrated
segments, rendered as **one Manim scene**, with the narration muxed in by Manim. It does 2D maths
explainers well but can't do 3D historical scenes, AI imagery, or a multi-source edit.

The goal: the same script-first workflow, producing historical and scientific documentaries. Each
segment can come from Blender (3D), Manim (diagrams, flowcharts, timelines), a ComfyUI still, or a
file. All of it is timed to the Kokoro narration and put together by FFmpeg.

## The target machine: is it OK for this?

Measured: **Ryzen 5 5600H (6C/12T), 16 GB RAM, GTX 1650 4 GB (laptop, plus Radeon iGPU), 171 GB
free on C:**. Blender 4.5.10 LTS and FFmpeg 9.1 installed 2026-12-01.

EEVEE benchmark (2026-12-01, GTX 1650, Blender set to High performance; the demo's `artifact_turntable`
shot, one procedural amphora on a plinth, studio light, camera push-in then orbit, a label):

| Quality | Frames | EEVEE samples | Time | s/frame | Per minute of 3D video |
|---|---|---|---|---|---|
| preview, 854×480 15 fps | 177 | 8 | 35 s | 0.20 | ~3 min |
| 720p, 30 fps | 353 | 32 | 210 s | 0.60 | ~18 min |
| 1080p, 30 fps | 353 | 48 | 579 s | 1.64 | ~49 min |

A simple scene; denser Phase 2 templates (cities, maps) will be slower. Plan on preview builds while
writing and one 1080p build overnight.

| Part | Verdict on this machine |
|---|---|
| Kokoro narration, Manim | Fine (already proven: about 5 min of render per minute of 720p video with characters) |
| Blender **EEVEE** at 720p/1080p, 30 fps | OK for stylised and low-poly documentary scenes. 1.6 s per frame at 1080p for a simple scene (benchmark above). 4 GB of VRAM means 2K textures, no heavy volumetrics, and modest polygon counts |
| Blender **Cycles** | Hero stills or very short shots only (tens of seconds per frame) |
| ComfyUI **SD 1.5** (+ ControlNet depth, upscaler) | Works: about 15–30 s per 512×768 image. GTX 16-series may need fp32 (`--force-fp32` if images come out black), so it is slower |
| ComfyUI **SDXL** | Only with `--lowvram`: minutes per image. Optional, not the default |
| Flux, AI video (SVD, Wan, Hunyuan, AnimateDiff at useful sizes) | **Not practical on 4 GB.** AI visuals will be stills given motion by camera moves or 2.5D parallax |

Hardware constraints the design has to respect:
1. **One GPU job at a time.** Blender and ComfyUI together overflow 4 GB, so the scheduler gets a
   GPU lock.
2. **Hybrid graphics.** Windows must run `blender.exe` on the NVIDIA GPU (Settings > Display >
   Graphics > High performance). Otherwise EEVEE renders on the 512 MB Radeon. Check Setup will
   detect this.
3. **16 GB RAM.** Run at most 2–3 Manim renders in parallel, and none while ComfyUI holds a model.
4. **Thermals.** A laptop doing multi-hour renders throttles. Every render is resumable from the
   per-segment cache, so a stop loses at most one clip.
5. The cheapest real upgrade is 32 GB RAM. The GPU is soldered to the board.

## What exists and gets reused

| Component | File | Reused as |
|---|---|---|
| Script model + validation (Problems tab) | `app/core/scriptmodel.py`, `app/core/pieces.py` | Extended with `source` (backend) and its keys |
| Narration with stale-segment detection | `runner/narrate.py`, `app/core/narration.py` (manifest hashes) | Unchanged. It is the clock for everything. Adds an optional pronunciation pass |
| Kokoro TTS, `durations.json` + `cues.json` (sentence starts) | `engine/tts_kokoro.py` | Unchanged; becomes the input to the timeline |
| Explainer engine: pieces, layouts, sentence-timed `at` | `engine/explainer.py`, `characters.py`, `look.py` | Unchanged (the sync rule: never edit `engine/`); new pieces are added in a `runner/` subclass |
| Project-folder scene | `runner/app_scene.py` `AppExplainer` | Base for a span renderer (a subset of segments, captions off in documentary mode) |
| Jobs as QProcess, cancel kills the whole process tree | `studio/jobs.py` (the old `app/ui/jobs.py` was removed with the old editor, 2026-12-09) | Runs the new pipeline CLI the same way |
| Progress markers `LAVG-*`, failure explanations | `app/core/progress.py` | New markers: `LAVG-STAGE`, `LAVG-CLIP`, `LAVG-FRAME` |
| Setup check | `runner/doctor_check.py` | Adds checks for Blender, FFmpeg, ComfyUI and the GPU |
| Tests: unit, off-screen e2e | `tests/test_core.py`, `tests/e2e.py` | Same pattern for the documentary pipeline |

## Architecture: narration first, clip per segment, FFmpeg final

```
script.json ─► validate ─► narrate (Kokoro, existing) ─► timeline.json (frames per segment, cue frames)
                                                           │
             ┌─────────────────────┬───────────────────────┼──────────────────────┐
         manim spans (CPU)   blender shots (GPU)   comfy stills (GPU) ─► motion   file clips
             └─────────────────────┴───────────────────────┴──────────────────────┘
                                  build/clips/<seg>.mkv  (silent, exact frame count)
                                                           │
                    compose (FFmpeg): concat ─ narration track ─ music ducking ─ loudnorm
                                      ─ ASS captions / header / logo ─ SRT sidecar ─ credits
                                                           ▼
                                                output/<name>_<q>.mp4
```

- **Synchronisation.** One `timeline.json` is computed from `durations.json`, `cues.json`, each
  segment's `tail`, and the script's `fps` (default 30). It gives every segment an exact start and
  end frame, and turns every cue into an absolute frame. Every backend renders exactly
  `end − start` frames and keyframes its events on cue frames. Durations are rounded on the
  cumulative time, never per segment, so there is no drift. The composer checks each clip with
  ffprobe: ±1 frame is padded or trimmed, anything more is an error that names the segment.
- **Manim spans.** Consecutive Manim segments render together in one Manim run, so `"keep": true`
  still works. Existing scripts with no `source` keys keep the current single-scene path, so
  nothing breaks.
- **Captions in documentary mode** come from the compositor (styled ASS, burned in, plus an SRT),
  so Manim, Blender and stills all look the same. Manim's own caption and header are switched off
  there by the subclass.
- **Caching.** Every clip, generated image and narration WAV is keyed by a content hash (the same
  idea as the narration manifest). Editing one segment re-renders only that clip.
- **Code location.** Everything new goes into the app repo. `engine/` stays an untouched copy
  synced from skolar-platform.

### Script additions (backwards compatible)

```json
{ "fps": 30, "mode": "documentary", "music": {"file": "music/bed.mp3", "duck_db": -14},
  "pronounce": {"Ashoka": "[Ashoka](/əʃˈOkə/)"},
  "segments": [
    { "id": "s03_city", "say": ["..."], "show": "...",
      "source": "blender",
      "scene": { "template": "ancient_city", "params": {"era": "mauryan", "time_of_day": "dusk", "seed": 4},
                 "shots":  [{"camera": "crane_down", "target": "palace", "at": 0},
                            {"camera": "orbit", "target": "stupa", "at": 2}],
                 "events": [{"do": "highlight", "target": "stupa", "at": 2},
                            {"do": "label", "target": "stupa", "text": "Sanchi Stupa, 3rd c. BCE", "at": 2}] } },
    { "id": "s04_painting", "source": "image",
      "image": { "prompt": "...", "seed": 12, "workflow": "sd15_still", "motion": "parallax_push",
                 "tag": "AI reconstruction" } },
    { "id": "s05_flow", "source": "manim",
      "visual": [{"t": "flow", "nodes": [["a","Trade"],["b","Taxes"],["c","Army"]], "edges": [["a","b"],["b","c"]], "at": [0,1,2]}] }
  ] }
```

## New files (in `local-animated-video-generator/`)

```
pipeline/__main__.py     python -m pipeline build|timeline|doctor <project> --quality preview|final [--only s03_city]
pipeline/timeline.py     durations + cues + tails + fps -> build/timeline.json
pipeline/plan.py         segments -> jobs (manim spans, blender shots, image shots, file clips) + content hashes
pipeline/scheduler.py    resource classes: gpu=1, cpu=N (from settings), subprocesses, LAVG- markers, cancel
runner/doc_scene.py      DocExplainer(AppExplainer): LAVG_SEGMENTS subset, doc mode, new pieces (flow, timeline, map, quote, lower_third, source)
backends/blender/render_shot.py   runs inside Blender (-b -P): builds a template, applies params, cameras, cue keyframes, renders
backends/blender/lib/    cameras.py, lights.py, highlight.py, labels.py, materials.py, assets.py (GLB/OBJ/FBX import), atmosphere.py
backends/blender/templates/<name>/  build.py (procedural, in git) + template.json (params schema, targets, rigs) [+ optional .blend]
backends/comfy/client.py          POST /prompt, poll /history, GET /view (stdlib only); placeholders filled from the script
backends/comfy/workflows/*.json   API-format graphs: sd15_still, sd15_controlnet_depth, upscale_x2, depth_map
backends/stills/motion.py         Ken Burns (FFmpeg zoompan on an upscaled still) or parallax (Blender image-plane + depth)
compose/ffmpeg.py        normalise clips, concat, narration track, sidechain ducking, loudnorm (-14 LUFS), overlays
compose/captions.py      ASS (styled from look.py colours and fonts) + SRT from show/say + timeline
assets/                  CC0 assets with a license.json each; credits are generated from these
```

## Phases (in priority order; Phase 1 also lays the minimum plumbing a Blender clip needs to reach a video)

**Phase 1: Blender automation, timeline, minimal compose**
1. Install Blender LTS (portable zip; path in settings) and FFmpeg (`winget install Gyan.FFmpeg`,
   which includes libass and x264). Extend `doctor_check.py`: Blender version, Cycles devices
   visible (CUDA/OptiX on the GTX 1650), EEVEE not on the iGPU, ffmpeg/ffprobe, free disk.
2. `pipeline/timeline.py` + unit tests (cumulative rounding, cue frames, tails).
3. `backends/blender/render_shot.py` with a JSON shot spec. It sets resolution, fps and frame range
   from the timeline and prints `LAVG-FRAME n total`. EEVEE by default: preview at 50% resolution
   with low samples, final at 1080p. Writes PNG frames, then ffmpeg encodes them to an
   FFV1/high-quality intermediate.
4. `lib/cameras.py`: dolly, push-in, orbit, crane, pan, rack focus, eased between cue frames.
   `lib/highlight.py`: emission pulse and outline. `lib/labels.py`: 3D or billboard text.
5. One template end to end: **`artifact_turntable`** (import any GLB, plinth, studio light, orbit, label).
6. `compose/ffmpeg.py` v1: concat clips, narration track (WAVs + tail silence), mux.
7. **Benchmark**: seconds per frame at 720p/1080p EEVEE on this GPU, written into the README.

**Phase 2: reusable 3D historical and scientific templates**
- `ancient_city`: procedural geometry nodes (walls, houses, temple or stupa, roads); params for
  era palette, density, time of day and seed; named targets for cameras and events.
- `tabletop_map`: a terrain or map board with tokens, animated arrows and territory fills
  (battles, trade routes).
- `globe_route`: Earth with NASA Blue Marble (public domain) and great-circle routes with markers.
- `museum_interior`: a gallery hall with frames and plinths that take ComfyUI stills or real images.
- `orbit_system` and `molecule` (scientific): planets or atoms from JSON data.
- Each template gets `template.json` (params with types and defaults, targets, supported
  cameras), a preview thumbnail, and a test that it builds headless in under N seconds.
- An `import_assets` helper and the license metadata convention, so credits are generated
  automatically.

**Phase 3: Manim and flowchart animation**
- `runner/doc_scene.py`:
  - span rendering (`LAVG_SEGMENTS`) and documentary mode (no Manim captions or header);
  - `flow`: nodes and edges, layered layout through networkx (already a Manim dependency), nodes
    and edges revealed per sentence;
  - `timeline` (years with events, the camera pans along);
  - `map` (Natural Earth GeoJSON outlines, highlights, routes);
  - `quote`, `lower_third` (name, date, place), `source` (an on-screen citation).
- Register the new pieces in `app/core/pieces.py` (templates for the Insert menu, validation).

**Phase 4: optional ComfyUI integration**
- ComfyUI portable (NVIDIA build) as its own install. The app only talks HTTP to
  `http://127.0.0.1:8188`.
- Models: one SD 1.5 photoreal checkpoint, ControlNet depth (SD 1.5), Depth Anything V2 small,
  RealESRGAN x2/x4.
- `image` segments: generate, then cache under `assets/generated/<hash>.png` with a sidecar
  recording prompt, seed, model and workflow. Re-renders never regenerate. An optional on-screen
  "AI reconstruction" tag (honesty matters in historical work).
- **Blender to ComfyUI bridge**: render a Blender depth pass, then ControlNet depth, to get a
  styled painting of a real 3D layout.
- Motion: `kenburns` (FFmpeg) or `parallax_*` (a Blender plane displaced by the depth map).
- If ComfyUI isn't running, validation reports it. `image.file` always works without it.

**Phase 5: Kokoro narration additions** (the core is already done)
- A `pronounce` map applied before TTS, using misaki's `[word](/phonemes/)` inline syntax. It is
  written to `build/tts/script.json`, so `engine/tts_kokoro.py` stays unchanged.
- Documentary voice presets (`bm_george`, `bm_lewis`, `am_michael`; Hindi `hm_omega`).
- A per-segment pause, so the narrator can leave room for a 3D reveal.

**Phase 6: automated sync and FFmpeg rendering, complete**
- The scheduler with the GPU lock, parallel CPU spans, and resume from cache.
- Compose v2:
  - transitions that keep the timing (dip-to-black, or cross-dissolve with clip handles);
  - music bed with `sidechaincompress` ducking and `loudnorm` two-pass;
  - ASS captions, header and logo overlays, SRT/VTT sidecars;
  - credits card from the asset licenses;
  - preview (540p, ultrafast) and final (1080p, x264 CRF 18) profiles.

**Phase 7: app UI**
- Generator jobs for the pipeline. The segment editor gets a Source selector and a parameter form
  generated from `template.json`; Insert piece covers the new pieces.
- Check Setup shows the new dependencies. Options adds Blender path, ComfyUI URL, CPU job count
  and fps.
- A per-clip progress list in the Output panel.

## Missing dependencies (summary)

| Need | Install | Size |
|---|---|---|
| Blender LTS | portable zip, path in settings | ~400 MB |
| FFmpeg full build | `winget install Gyan.FFmpeg` | ~150 MB |
| ComfyUI portable + CUDA torch | separate folder (optional) | ~3 GB |
| SD 1.5 checkpoint, ControlNet depth, Depth Anything, RealESRGAN | ComfyUI `models/` | ~3–4 GB |
| Natural Earth, Blue Marble, Poly Haven HDRIs/textures (CC0/public domain) | `assets/` | ~0.5–1 GB |
| Python | nothing new for the engine venv (networkx comes with Manim; the Comfy client is stdlib) | — |

## Verification

- **Unit** (`tests/test_*.py`, no engines): timeline rounding and cue frames, plan grouping
  (Manim spans and `keep`), content hashes, Comfy placeholder filling, ASS/SRT output, the FFmpeg
  command builder, validation of the new segment kinds.
- **Integration** (`tests/doc_e2e.py`): a sample 6-segment documentary (Manim title, Blender
  `artifact_turntable`, `flow`, an image from a file, `ancient_city`, Manim summary), then narrate,
  then a preview build. ffprobe checks:
  - total duration equals the timeline ±1 frame;
  - every clip has its exact frame count;
  - the audio stream is present and loudness is within ±1 LU of target;
  - the SRT has one cue per sentence.
  It then re-runs with one segment edited and asserts only that clip re-rendered.
- **Comfy test** (skipped when the server is down): one 512×512 SD 1.5 image comes back and is
  cached.
- **Regression**: the existing `tests/e2e.py` (the Pythagorean sample, single-scene path) still
  passes byte-for-byte in timing.
- **Manual**: watch the preview and confirm each 3D event lands on its sentence.

## Notes

- The repo has no git remote yet: add one before this grows.
- Everything stays offline once models are downloaded. Have historical claims, names and
  pronunciation checked by a person: the scripts, voice and AI images are machine-made.
