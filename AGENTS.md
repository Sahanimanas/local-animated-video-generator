# Project instructions for coding agents

## Mission

Maintain a script-driven, locally rendered educational documentary pipeline for historical discoveries, inventions, mathematics, science, and technology. Extend the existing project without breaking its current mathematics-video workflow.

## Before changing anything

1. Inspect the repository tree and read the existing README, scripts, render commands, and schemas.
2. Identify the current entry points for TTS, sentence cues, animation, and MP4 rendering.
3. Reuse existing components where possible. Do not assume paths or commands from proposed documentation exist.
4. Make a short implementation plan and identify files that will change.
5. Do not overwrite or delete existing assets, scripts, or renders without explicit approval.

## Architecture rules

- Python is the orchestrator, not the universal drawing engine.
- Blender handles 3D environments, objects, camera motion, and 3D animation.
- ComfyUI is optional for generated images and compatible local workflows; do not assume a model is installed.
- Manim handles precise mathematical/scientific animations.
- SVG/Python or Graphviz-backed layouts handle deterministic flowcharts, timelines, and relationship maps.
- Preserve the existing Kokoro/TTS and sentence cue workflow unless there is a clear, tested reason to change it.
- FFmpeg or the repository's existing renderer handles final composition.
- Keep renderer adapters independent and communicate through validated scene specifications.

## Historical and scientific integrity

- Separate research evidence, narration, and visual instructions.
- Maintain a claim ledger with source title, publisher/author, URL or stable identifier, publication date when available, and the claims supported.
- Prefer primary documents and reputable scholarly, museum, university, and scientific sources.
- Mark uncertainty, disputed interpretations, and reconstructions explicitly.
- Never fabricate quotations, dates, dialogue, motives, or historical events.
- Do not project modern terminology or notation onto historical people without explaining the difference.
- Do not state that a person single-handedly invented something when the evidence shows a longer or collaborative development.
- Require human review of the research and final narration before publication.

## Asset and copyright rules

- Track provenance and license for external assets.
- Prefer original procedural assets, public-domain works, and assets with clear reuse licenses.
- Do not assume online images, movie stills, music, scans, or character designs are free to reuse.
- Do not use unlicensed copyrighted footage or music in generated outputs.
- Use original visual reconstructions and label them as reconstructions where appropriate.

## Engineering rules

- Use small, typed, documented scene schemas.
- Validate inputs before starting expensive renders.
- Make render settings configurable: resolution, frame rate, quality, device, samples, and output directory.
- Support preview rendering before final rendering.
- Make stages restartable; do not rerender completed scenes when inputs and settings have not changed.
- Record tool versions, input hashes where practical, output paths, and warnings in a build manifest.
- Handle missing optional tools gracefully with actionable errors.
- Do not silently substitute one renderer for another.
- Add tests for schema validation, timing, asset references, and renderer adapters.
- Keep secrets, tokens, and private paths out of source control and logs.

## Agent execution

- Use the relevant skill in `.claude/skills/` for the task.
- Run only commands that are documented in the repository or verified by inspecting package scripts and entry points.
- Ask before installing large models, downloading large assets, changing system drivers, or modifying global environment configuration.
- Use low-resolution previews before full renders.
- Report what was actually run, what passed, what failed, and what remains unverified.
- Never claim a render succeeded unless the output file exists and has been checked.

## Definition of done

A change is complete when relevant tests pass, the current maths pipeline remains functional, a preview or equivalent test validates the new path, and documentation describes any new configuration or dependencies.
