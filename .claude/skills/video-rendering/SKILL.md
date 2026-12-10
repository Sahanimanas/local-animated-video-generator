---
name: video-rendering
description: Orchestrate scene rendering, narration synchronization, captions, and final MP4 export.
---

# Video rendering

## Objective
Build the final video reproducibly from validated scene renders and narration assets.

## Workflow
1. Inspect the project's existing render entry point and command conventions.
2. Validate the script, scene plan, audio files, cue files, and asset references.
3. Build a dependency graph so unchanged scenes can be reused.
4. Render previews before full-quality output.
5. Render scene backends in a controlled order or bounded parallelism based on available hardware.
6. Synchronize scene events with the existing sentence cue data.
7. Compose scenes, transitions, captions, narration, and approved sound design.
8. Use the repository's existing FFmpeg or Python composition path where possible.
9. Verify the final MP4 with metadata inspection and playback/frame sampling.
10. Write a build manifest with inputs, tool versions, settings, outputs, warnings, and timestamps.

## Rules
- Never invent a successful output path.
- Do not overwrite a previous final render without confirmation or versioning.
- Fail early when required assets or audio are missing.
- Treat AI-generated video as optional and do not block deterministic renderers on it.
- Keep audio levels intelligible and avoid clipping.
- Check that the final duration is consistent with the audio and scene timeline.
- Preserve the existing dashboard output directory convention unless the project owner approves a change.

## Output
Return final MP4, preview MP4, build manifest, validation report, and any warnings.
