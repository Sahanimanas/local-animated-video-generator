---
name: blender-scene
description: Build and render reusable Blender scenes for historical environments, scientific objects, and 3D explanatory sequences.
---

# Blender scene production

## Objective
Use Blender as a specialized 3D renderer, controlled by Python scripts and reusable templates.

## Before implementation
1. Check whether Blender is installed and record its version.
2. Inspect the repository's existing Blender scripts, asset conventions, and render settings.
3. Confirm the target device and available render engine. Do not assume CUDA or a particular GPU.
4. Create a low-cost preview configuration before final quality settings.

## Workflow
1. Translate the scene specification into a scene graph: environment, objects, characters, lights, camera, and animation.
2. Reuse existing assets where licensing and provenance are known.
3. Prefer procedural geometry and original assets for simple props.
4. Use camera framing, lighting, depth, and motion to guide attention.
5. Keep scene elements modular and name objects consistently.
6. Animate with explicit start/end frames or time-based events.
7. Render a short preview and inspect it before full rendering.
8. Save the `.blend` project and render output where the project expects them.
9. Record Blender version, render engine, device, resolution, frame rate, and output path in the manifest.

## Automation requirements
- Prefer Blender background mode for repeatable batch rendering.
- Keep scripts idempotent where practical: rerunning should not duplicate objects or corrupt the scene.
- Pass configuration through files or command-line arguments, not hard-coded machine paths.
- Handle missing assets with clear errors.
- Keep a CPU or lower-quality preview fallback.
- Do not download large assets or models without approval.

## Visual integrity
- Treat ancient environments and people as reconstructions unless based on specific documented evidence.
- Do not present speculative clothing, architecture, tools, or gestures as confirmed facts.
- Avoid unlicensed recognizable copyrighted characters or film scenes.

## Output
Return the `.blend` file, rendered scene(s), render log, and a concise list of assumptions and unresolved asset requirements.
