---
name: visual-scene-planning
description: Convert approved documentary narration into renderer-neutral visual scenes and timed animation events.
---

# Visual scene planning

## Objective
Create a scene plan that communicates each narration segment visually. The plan must be renderer-neutral until a renderer is selected.

## Workflow
1. Read the approved script and claim ledger.
2. For every segment, identify the single main idea the viewer should understand.
3. Choose the simplest effective visual type:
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
4. Select a renderer based on the visual requirement:
   - Blender for 3D environments and objects.
   - ComfyUI for optional generated stills or supported local workflows.
   - Manim for precise math/science animation.
   - SVG/Python for deterministic diagrams and labels.
   - Existing character renderer for established 2D characters.
5. Define assets, camera/layout, animation events, and approximate timing.
6. Ensure every scene supports the narration; avoid decorative visuals that imply unsupported facts.
7. Add transitions only when they help explain continuity or change of time/place.
8. Validate scene references and timing against the narration cue data.

## Scene specification
Use explicit fields such as:
- `type`
- `renderer`
- `duration_estimate`
- `assets`
- `layout`
- `camera`
- `events`
- `caption`
- `evidence_refs`
- `reconstruction_label`

Events should use seconds relative to the segment start unless the existing project has a different timing contract. Follow the existing cue format rather than introducing a competing timing source.

## Rules
- Never embed factual claims only in an image prompt; put them in the research/script layer.
- Do not ask a renderer to invent historical details.
- Mark reconstructed environments, clothing, tools, and scenes as illustrative where appropriate.
- Keep text readable at the target video resolution.
- Avoid overloading a scene with too many simultaneous elements.
- Prefer clear visual hierarchy and consistent design tokens.
- Use a deterministic fallback for diagrams; do not require generative AI for basic arrows, nodes, labels, or timelines.
- Produce a scene manifest and list missing assets before rendering.
