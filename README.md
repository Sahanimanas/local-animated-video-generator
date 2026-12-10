# Historical & Scientific Explainer Video Engine

A script-driven, locally rendered pipeline for producing educational documentaries about the history of inventions, discoveries, mathematics, science, and technology.

The system is designed to extend an existing Python-based video pipeline rather than replace it. It keeps narration, timing, and final rendering reusable while adding specialized visual backends for 3D scenes, generated illustrations, diagrams, timelines, and scientific animations.

## Goals

- Turn a researched topic into a source-backed documentary script.
- Convert the script into typed visual scenes.
- Render each scene with the most suitable engine.
- Synchronize narration, captions, and visual events.
- Produce a reviewable MP4 with a reproducible build manifest.
- Keep the pipeline modular: adding a new topic should normally require content and scene data, not new renderer code.

## Existing pipeline compatibility

The current project already has these concepts:

- One JSON script per video, with narration (`say`), caption (`show`), and visual instructions (`visual`).
- Kokoro-based offline TTS, producing audio per segment and sentence timing cues.
- Python animation/rendering code that consumes the script and cue data.
- Shared character artwork, styles, and final MP4 rendering.

Preserve those working components. Extend the current schema and renderer incrementally; do not rewrite the existing maths pipeline as part of the first implementation.

## Proposed architecture

```text
Topic
  |
  v
Research pack (claims, sources, dates, uncertainty)
  |
  v
Narrative script (segments, narration, captions)
  |
  v
Scene plan (typed visual specifications)
  |
  +--> Blender: 3D environments, objects, camera animation
  +--> ComfyUI: generated stills / supported image-to-video workflows
  +--> Manim: mathematics and precise scientific diagrams
  +--> SVG/Python: flowcharts, timelines, maps, labels
  +--> Existing character engine: reusable 2D presenters
  |
  v
Python orchestrator
  |
  +--> Kokoro narration + sentence cues
  +--> Scene renderers
  +--> Captions / transitions / audio mix
  |
  v
FFmpeg composition + validation
  |
  v
Review MP4 + build manifest
```

Claude Code and Codex are development/operator agents. They plan work, edit code, invoke approved local commands, inspect failures, and improve the pipeline. They are not renderers themselves. Rendering is performed by Blender, Manim, ComfyUI workflows, Python/SVG code, and FFmpeg.

## Suggested repository layout

Adapt this to the existing repository instead of moving working files unnecessarily.

```text
design/ai-tutor/video/
├── README.md
├── AGENTS.md
├── scripts/
│   ├── maths/
│   └── history/
├── research/
│   ├── source_collector.py
│   ├── claim_ledger.py
│   └── research_schema.json
├── schemas/
│   ├── video.schema.json
│   └── scene.schema.json
├── engines/
│   ├── orchestrator.py
│   ├── historical.py
│   ├── blender_renderer.py
│   ├── comfyui_renderer.py
│   ├── manim_renderer.py
│   ├── diagram_renderer.py
│   ├── timeline_renderer.py
│   └── existing_character_adapter.py
├── assets/
│   ├── historical/
│   ├── characters/
│   ├── backgrounds/
│   └── audio/
├── audio/
├── renders/
├── manifests/
├── tests/
└── .claude/
    └── skills/
        ├── historical-research/SKILL.md
        ├── documentary-script/SKILL.md
        ├── visual-scene-planning/SKILL.md
        ├── blender-scene/SKILL.md
        ├── comfyui-visuals/SKILL.md
        ├── manim-diagrams/SKILL.md
        ├── narration-audio/SKILL.md
        ├── video-rendering/SKILL.md
        └── quality-review/SKILL.md
```

## Core production contract

Every video should have three distinct data layers:

1. **Research pack:** evidence and source records. It is not narration.
2. **Narrative script:** what the narrator says and what captions display.
3. **Scene plan:** what appears on screen and how it changes over time.

Do not mix unsupported historical claims into the scene plan. Visual reconstruction is not evidence.

**Every narration is in Hinglish.** `say` is in Devanagari, with English technical words and numbers
written in Devanagari. `show` and on-screen text are in Roman Hinglish. The voice is `hf_alpha` at
speed 1.2, with the font `Nirmala UI`. An English version is made only on request, as a separate
project. Details: `.claude/skills/narration-audio/SKILL.md`.

### Suggested segment shape

```json
{
  "id": "segment_001",
  "say": "Long before modern algebra, Babylonian scribes solved numerical problems involving areas and lengths.",
  "show": "Babylonian mathematics",
  "visual": {
    "type": "historical_scene",
    "renderer": "blender",
    "asset_refs": ["babylonian_tablet_01"],
    "events": [
      {"at": 0.0, "action": "camera_fade_in"},
      {"at": 1.5, "action": "highlight_tablet"}
    ]
  },
  "evidence_refs": ["claim_001"]
}
```

The `at` values are seconds relative to the segment start. Keep the sentence cue file as the authoritative source for narration sentence timing when available.

### Supported visual types

Start with a small stable vocabulary:

- `historical_scene`
- `generated_illustration`
- `flowchart`
- `timeline`
- `relationship_map`
- `scientific_animation`
- `math_animation`
- `document_or_artifact`
- `character_scene`
- `title_card`

Each visual type must have a documented schema and a renderer adapter. Unknown types should fail clearly or use an explicitly configured fallback; never silently render the wrong visual.

## Research and historical accuracy

For history and science documentaries:

- Maintain a claim ledger. Each important factual claim should have one or more source references.
- Prefer primary sources, academic publications, museums, universities, and reputable scholarly references.
- Record dates as ranges when exact dates are uncertain.
- Distinguish established facts, scholarly interpretations, disputed claims, and illustrative reconstructions.
- Do not invent quotations, dialogue, thoughts, motivations, or scenes.
- Do not present a modern equation, name, symbol, or concept as if historical people used it in that form.
- Explain uncertainty in the narration where it matters.
- Have a human review the research and final script before publication.

For example, when discussing Babylonian quadratic problems, say that surviving Babylonian texts contain numerical procedures equivalent to solving certain quadratic problems. Do not claim that Babylonian scribes wrote the modern symbolic quadratic formula.

## Copyright and asset provenance

- Prefer original procedural scenes, public-domain materials, openly licensed assets, or assets with documented permission.
- Store asset source, author, license, and attribution requirements in an asset manifest.
- Do not assume that a movie still, museum photograph, book scan, music track, or generated likeness is free to reuse.
- Avoid recreating copyrighted film scenes or using copyrighted characters as a shortcut for historical visualization.
- Use original visual interpretations and clearly label reconstructions.

## Rendering strategy

Use the simplest renderer that can accurately communicate the idea:

| Visual need | Preferred renderer |
|---|---|
| Precise equations, geometry, graphs | Manim / existing maths renderer |
| Flowcharts and relationship maps | SVG/Python or Graphviz layout + SVG animation |
| Historical environments and 3D objects | Blender |
| Illustrative stills and concept art | ComfyUI with a locally available model |
| 2D frame-by-frame character animation | Existing character engine or OpenToonz |
| Compositing and final assembly | Existing Python pipeline + FFmpeg; Natron only if needed |

Do not route every scene through Blender or AI image generation. Keep diagrams crisp and deterministic. Use generated visuals only where they add value.

## Local hardware constraints

The known development machines include a Windows laptop with GTX 1650 4GB VRAM and 16GB RAM, and a MacBook Air M2 with 16GB unified memory.

Design for graceful degradation:

- Prefer CPU-friendly workflows for research, script validation, SVG diagrams, and audio where practical.
- Keep Blender scenes lightweight and test Eevee/CPU/GPU availability on the target machine.
- Treat modern local image-to-video models as optional; do not make them a required dependency.
- Use low-resolution previews before full-resolution rendering.
- Make render resolution, samples, frame rate, and quality configurable.
- Avoid assuming CUDA is available on the Mac.
- Record the selected device and renderer version in the build manifest.

## Agent workflow

Use Claude Code skills in `.claude/skills/`. Use `AGENTS.md` as the shared project instruction file for Codex and other coding agents.

Recommended workflow:

1. Inspect the repository and current pipeline before editing.
2. Read `AGENTS.md` and the relevant skill.
3. Research and produce a claim ledger.
4. Draft the script and get human approval.
5. Generate a scene plan and validate it against schemas.
6. Render a short preview (one or two scenes).
7. Review narration, factual accuracy, visual continuity, and timing.
8. Render the full video.
9. Run automated checks and produce a build manifest.
10. Present the output and any unresolved warnings.

Agents must not overwrite existing scripts, assets, or renders without checking the target and asking when the change is destructive or ambiguous.

## Quality gates

A video is not complete until:

- All factual claims have evidence references or are explicitly marked as interpretation.
- All scene types are supported and all referenced assets exist.
- Narration files and cue files are present.
- Audio and video durations are within the configured tolerance.
- No scene is unintentionally blank, frozen, or missing.
- Captions match the approved narration.
- The final MP4 can be opened and played.
- The build manifest records input versions, tool versions, output paths, and warnings.
- A human has reviewed historically sensitive claims and visual reconstructions.

## Suggested first milestone

Build one short proof-of-concept video: **How Babylonian mathematicians solved problems equivalent to quadratic equations.**

Use:
- Blender for one short original reconstruction of a Mesopotamian writing environment.
- Existing Kokoro TTS for narration.
- Manim or the current maths engine for the geometric completion demonstration.
- SVG/Python for a simple historical timeline.
- FFmpeg for final assembly.

Keep the first milestone to 60–120 seconds. Do not introduce ComfyUI image-to-video until the deterministic pipeline works end to end.

## Commands

Document the real project commands here after inspecting the repository. Do not invent commands or assume the following placeholders exist.

```bash
# Example only — replace with the actual project entry points.
python -m engines.orchestrator --script scripts/history/example.json --preview
python -m engines.orchestrator --script scripts/history/example.json --render
```

## Definition of done

A new topic can be produced by adding a research pack and script/scene data, then invoking the orchestrator. A new renderer should only be needed when the project introduces a genuinely new visual capability.
