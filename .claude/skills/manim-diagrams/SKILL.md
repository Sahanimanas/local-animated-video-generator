---
name: manim-diagrams
description: Create precise animated mathematical, scientific, flowchart, and conceptual diagrams using Manim.
---

# Manim and deterministic diagrams

## Objective
Create legible, accurate animations for mathematical reasoning, scientific processes, timelines, and conceptual relationships.

## Renderer selection
- Use Manim for mathematical transformations, equations, geometric constructions, graphs, and animations requiring precise timing.
- Use SVG/Python or Graphviz-backed layout for simple flowcharts, trees, relationship maps, and timelines when that is more maintainable.
- Do not use Manim merely to draw a static box-and-arrow chart if a simpler renderer is sufficient.

## Workflow
1. Read the scene specification and identify the learning objective.
2. Verify mathematical/scientific correctness independently of the animation.
3. Define coordinate systems, layout, labels, colors, and animation sequence.
4. Keep equations and labels editable and rendered as text/vector objects.
5. Animate one conceptual change at a time.
6. Ensure the narration cue timing aligns with the visual event timing.
7. Render a low-resolution preview, inspect legibility, then render final quality.
8. Add a test or validation for key numerical values and diagram connections.

## Rules
- Never fake a mathematical step for visual convenience.
- Check units, signs, labels, arrow directions, and numerical results.
- Avoid overly small text and unnecessary visual clutter.
- Do not imply a historical person used modern notation unless the narration explicitly explains it is a modern representation.
- Keep diagrams deterministic and avoid generative image models for exact mathematical content.

## Output
Return source code, preview/final render, and a short explanation of the mathematical or conceptual checks performed.
