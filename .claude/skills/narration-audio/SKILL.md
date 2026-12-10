---
name: narration-audio
description: Generate narration audio and sentence-level timing cues using the project's existing Kokoro/TTS workflow.
---

# Narration and audio

## Objective
Preserve and use the existing offline TTS workflow, voice selection, segment audio convention, and sentence cue format.

## Language: every narration is in Hinglish
Every video must be narrated in Hinglish. Make an English narration only when the user asks for one,
and then as a separate project beside the Hinglish one, not instead of it.

- Script settings: `"language": "hinglish"`, `"voice": "hf_alpha"` (or `hm_omega` for a male voice),
  `"speed": 1.2`, `"font": "Nirmala UI"`.
- `say` is in Devanagari. Keep English maths, science and history words in English, written in
  Devanagari: क्वाड्रेटिक इक्वेशन, स्क्वेयर, बेस सिक्स्टी. Say numbers in English, written in Devanagari:
  सिक्स्टी, थ्री पॉइंट फ़ाइव. This is what Kokoro's Hindi voice reads well.
- `show`, and every word drawn on screen (labels, notes, captions in 3D scenes), is Roman Hinglish:
  "Seedha wedge = 1, corner wedge = 10".
- Hinglish runs longer than English for the same content (about 15% at speed 1.2). After narrating, check
  the length with `python -m pipeline timeline <project> --quality 720p` before rendering.
- Narrate on the CPU while Blender renders: `CUDA_VISIBLE_DEVICES=` (empty), so Kokoro does not take the GPU.
- The reference examples are the Hinglish scripts in `skolar-platform/design/ai-tutor/video/scripts/*.hinglish.json`
  and `Documents/Explainer videos/babylonian-quadratics-hinglish/script.json`.
- A native Hindi speaker must review the pronunciation before publication.

## Workflow
1. Inspect the current TTS scripts and README before running commands.
2. Confirm language, script convention, voice IDs, speed, sample rate, and output directory.
3. Validate the script text and pronunciation glossary.
4. Generate one WAV per segment using the existing project convention.
5. Generate or preserve sentence-start cue data in the established format.
6. Check file existence, duration, clipping, silence, and pronunciation on a sample.
7. Do not regenerate audio unnecessarily when the source text and voice settings have not changed.
8. Record voice/model version and settings in the manifest.

## Rules
- Do not silently switch from the current Kokoro workflow to another TTS engine.
- Preserve the project's Hinglish/Devanagari conventions.
- Keep narration content aligned with the approved factual script.
- Flag names, ancient-language terms, and technical vocabulary for human pronunciation review.
- Do not claim native-level pronunciation without human review.
- Keep music and sound effects separate from narration stems.

## Output
Return segment WAVs, cue data, pronunciation warnings, and audio validation results.
