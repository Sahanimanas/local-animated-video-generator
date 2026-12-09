# Session checkpoint, 2026-12-09 (Video Studio)

## Task

The old JSON editor was replaced by **Video Studio** (`studio/`, user guide `docs/STUDIO.md`): plain script ->
narrated, animated video in any ratio. Since then: AI scenes (Claude draws each video as a web page), the
Script Writer tab (YouTube lectures, notes pages, files -> a TTS-tuned script), and, last, **AI scenes drawn
by several Claude agents at once** (28eeb64): chapters of 10-30 sentences, one page each, up to "Claude agents
at once" (Settings, default 6). The user has the Claude Ultra plan and wants a 1-hour video in ~15 min.

## Decisions that are not in the code

- Sarvam key: only in `%LOCALAPPDATA%\VideoStudio\settings.json`, never in the repo or chat. The account had
  100 credits; about 2,100 characters used so far (Rainbow, Real Numbers, Qutub Minar). No key tests or voice
  previews unless needed. Re-rendering a script with the same voice costs nothing (voice cache).
- **Ask before opening or closing the Video Studio window.** The user stopped both attempts on 2026-12-09
  (kill + restart, then a plain start). Never take full-screen screenshots (one captured their browser).
  Kill only specific PIDs, never by image name.
- Run independent work as parallel agents (user preference).
- Local voices: Parler on the GPU (fills 3.2-3.5 GB of 4); Kokoro, Indic-TTS, Whisper on the CPU. Edge's
  GPU mode is 18x slower: the recorder runs Edge on the CPU. NVENC helps only beside parallel painters.
- TTS scripts: all Devanagari, no digits or symbols, nukta, commas for breaths, short sentences, Parler scenes
  under 350 chars (studio/ttslint.py enforces it).
- `README.md`, `AGENTS.md`, `.claude/skills/` are the user's uncommitted files: never commit them.

## Measured (this laptop: Ryzen 5 5600H, GTX 1650)

5-min Real Numbers, Sarvam, AI scenes, 1080p, ONE Claude agent: 12 min 10 s = voice 34 s, Claude 8 min 26 s
(69%), recording 3 min 7 s. Learnt Claude time: ~2.5 min + 6 s a sentence. Projected 1 hour: ~2 h 25 min.

## Not done yet

1. **The parallel-agents build has not run on a real video.** Tests pass (136 + 14 new, 2 skipped); the
   fallback page was rendered through the real check. Test: with the user's OK, open the window, send
   `20261209-170639-real-numbers-...-16x9`'s form (all 11 voice scenes are cached: 0 credits) with
   `python -m studio.send`; expect 6 chapters, Claude ~3.5 min instead of 8.5. Check the seams between chapter
   pages in the video and update the measured numbers in docs/STUDIO.md.
2. The rest of the "Long video" plan the user was offered: overlap the stages per chapter (record chapter 1
   while Claude draws chapter 3), Sarvam scenes voiced 4 at a time, record still frames once (skip identical
   frames), template scenes Claude fills in (no check rounds), more browsers on bigger machines.
3. Old documentary work (Babylonian videos): act on the user's review; s05 label overlap; ROADMAP benchmark.

## Next step

Ask the user whether to open Video Studio and run item 1.
