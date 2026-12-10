---
name: comfyui-visuals
description: Generate optional still illustrations and compatible local image/video workflows through ComfyUI.
---

# ComfyUI visuals

## Objective
Use ComfyUI as an optional visual-generation backend, not as a required dependency for every scene.

## Workflow
1. Check whether ComfyUI is installed, reachable, and which models/custom nodes are actually available.
2. Inspect existing workflows before creating or changing one.
3. Match the scene plan's aspect ratio, style, subject, and intended use.
4. Generate a small preview batch and review consistency before producing final assets.
5. Save workflow JSON, model identifiers, seed, settings, and output paths.
6. Register generated assets in the asset manifest with provenance and generation metadata.
7. If image-to-video is requested, verify that the installed model and hardware can support it before running.
8. Keep a static-image fallback if video generation is unavailable or too expensive.

## Prompting
Prompts should specify:
- subject and action
- historical period and region where supported by research
- composition and camera framing
- visual style and lighting
- aspect ratio
- elements that must not appear
- whether the image is an illustrative reconstruction

Avoid adding unsupported historical specifics just to make an image more detailed.

## Rules
- Never assume a model, custom node, or workflow exists; inspect first.
- Do not automatically download large checkpoints.
- Do not overwrite a known-good workflow.
- Avoid text-heavy generated images; add titles, labels, and diagrams programmatically.
- Keep people and visual style consistent across scenes when recurring characters are needed.
- Do not use copyrighted characters, movie frames, or protected artwork without appropriate rights.
- Record model license and asset provenance when known.
- Do not claim an image/video was generated until the output exists and has been inspected.

## Output
Return generated assets, workflow JSON, generation metadata, and any limitations or manual review notes.
