---
name: quality-review
description: Review a documentary build for factual integrity, visual quality, audio synchronization, and technical correctness.
---

# Quality review

## Objective
Find issues before a video is published. Review both the evidence and the rendered artifact.

## Review checklist

### Research
- Are important factual claims linked to evidence?
- Are dates and attributions appropriately qualified?
- Are disputed interpretations identified?
- Are reconstructions clearly distinguished from documented facts?
- Are quotations exact and properly sourced?

### Script
- Does narration explain the problem, reasoning, development, and significance?
- Is the language understandable when heard once?
- Are captions accurate and concise?
- Are modern terms or notation attributed correctly?

### Visuals
- Does every scene support the narration?
- Are diagrams logically and mathematically correct?
- Are text and labels readable at final resolution?
- Are characters, props, and environments consistent?
- Are generated or reconstructed scenes misleadingly presented as archival evidence?
- Are assets licensed and attributed as required?

### Audio and timing
- Are all segment audio files present?
- Do sentence cues align with spoken sentences?
- Are there abrupt cuts, clipping, long unintended silences, or mismatched captions?
- Does the video end cleanly?

### Technical
- Does the MP4 open and play?
- Are resolution, frame rate, aspect ratio, and audio codec correct?
- Are there blank, frozen, corrupted, or missing scenes?
- Does the build manifest match the actual output?

## Output
Produce:
- `quality_report.md`
- severity-ranked issues: `blocker`, `major`, `minor`, `suggestion`
- exact segment/scene IDs for each issue
- evidence for each reported issue
- a clear `ready_for_human_review` or `not_ready` conclusion

Do not mark a video publication-ready solely because the render command exited successfully. A human must review historical accuracy and the final video.
