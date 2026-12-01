# Session checkpoint, 2026-12-01 (second session, end)

## Task

Phase 1 of `docs/ROADMAP.md` is done. Then the user asked for the README's first milestone: a 2-minute
3D 720p video, "How did the Babylonians solve quadratic equations?", then a Hinglish version, then a rule
that every narration is in Hinglish. All three are done.

## Decisions that are not in the code

- The user rewrote `README.md` (now the project spec, "Historical & Scientific Explainer Video Engine")
  and added `AGENTS.md` and `.claude/skills/` (9 skills). Follow them: research with a claim ledger, then
  the script, then preview, then the final build, the manifest and a quality report.
- **Every narration is in Hinglish** (user rule, 2026-12-01): `say` in Devanagari with English terms and
  numbers transliterated, `show` and on-screen text in Roman Hinglish, `hf_alpha` at speed 1.2, Nirmala
  UI. English only on request, as a separate project. Written into the narration-audio and
  documentary-script skills and the README; not committed (those files are the user's, uncommitted).
- Speed choices the user approved: no second preview, 16 EEVEE samples, 24 fps (`"fps": 24` in the script).
- Kokoro takes CUDA by itself: narrate with `CUDA_VISIBLE_DEVICES=` while Blender renders.
- Blender crashed once mid-render (s03 frame 645, no crash log); the rerun resumed from the frames on disk.

## Done (committed)

- Phase 1: 8e05277, 8d6f0ee, d05c7ea, 157904d, 3ab9097 (see docs/ROADMAP.md)
- 18a91c0 templates `clay_tablet` (cuneiform numerals by Boolean wedge cutters) and `cut_and_paste`
  (completing the square in slabs; events build, cut, halve, move, corner, complete, answer, note)
- f7fb3f8 final builds use the script's "fps"; a127830 `<video>.manifest.json` beside every build

## The videos (in Documents\Explainer videos, outside the repo)

- `babylonian-quadratics/`: English, 115.6 s, `output/babylonian-quadratics_720p.mp4`
- `babylonian-quadratics-hinglish/`: Hinglish, 131.5 s, `output/babylonian-quadratics-hinglish_720p.mp4`
- Each has `research/` (claim ledger, summary, timeline, open questions), a `quality_report.md`, and a
  manifest. Both are ready_for_human_review, not publication-ready.

## Uncommitted, not mine

`README.md` (the user's rewrite plus my Hinglish rule), `AGENTS.md`, `.claude/skills/` (plus my Hinglish
edits to narration-audio and documentary-script). Commit only when the user says so.

## Next step

1. Act on the user's review of the two videos (the open questions in each `research/open_questions.md`).
2. Fix the s05 label overlapping the tablet (a larger "lift", or a later "at").
3. ROADMAP: the README benchmark item is still open; then Phase 2 templates.
