# Video Studio

A plain script in, a narrated, animated video out, in the aspect ratio you choose.

    Desktop shortcut "Video Studio"   the app window (one at a time: opening it again brings it forward)
    run.bat                           the same, from the project folder
    run.bat --browser                 the same UI in your browser (http://127.0.0.1:<port>/)

The shortcut is made by `scripts\install-shortcut.ps1` (add `-StartMenu` for a Start menu entry too); the icon
is drawn by `scripts\make_icon.py` into `studiossets\`. It is a Windows desktop app running from this
folder's `.venv-app` (PySide6), not a separate installed .exe: keep the folder where it is.

To hand a script file to the open window (it fills the form, then generates it in view):

    .venv-app\Scripts\python -m studio.send script.txt [--ratio 9:16 --engine sarvam --voice ... --style kinetic]

## Writing the script

Plain text, no JSON:

```text
# सोलर पैनल कैसे काम करता है?            <- optional title: a title card opens the video

## Sunlight                               <- optional heading for the next scene (Slides shows it as the slide title)
धूप असल में छोटे-छोटे energy packets से बनी होती है, जिन्हें photons कहते हैं।

A blank line starts a new scene.
```

- Each scene is voiced in one pass, so the intonation flows across its sentences. Sentences end at `.`, `?`,
  `!` or `।`. A scene longer than 2,400 characters is split at a sentence (Sarvam takes 2,500 per request).
- The same text is spoken and shown as captions. For Hinglish, write the spoken words in Devanagari with
  English terms as they are said (the voices read Devanagari Hinglish most naturally); captions render
  Devanagari correctly in every font (Qt shapes it and falls back to Nirmala UI).

## Script Writer (the "Write script" tab)

Turns source material into a ready script: **YouTube lectures** (subtitles via yt-dlp, or the audio transcribed
with faster-whisper when a video has none), **web pages** (notes sites), **PDF / Word / text / subtitle files**
(PDFs Claude cannot get text from are read by Claude itself) and **pasted transcripts**. Steps: Fetch sources →
Clean → Write → Tune → Done, with the same live ETA as videos.

- **Clean:** classroom and channel talk is removed: greetings ("hello bacho, kya haal chal hai"), attendance
  ("kya sab aa gaye hain, chalo class shuru karein"), mic and screen checks, chat housekeeping, like/share/
  subscribe, promos, "theek hai? samjhe?". A rule-based first pass (`studio/sources.py: prefilter`), then Claude
  removes the rest. Everything removed is listed in the "Removed from source" tab so you can check it.
- **Write:** Claude Code (`claude -p`) keeps only the subject, re-checks the maths of worked examples, never adds
  facts, fixes obvious auto-caption errors, and lists what it simplified or could not reconstruct in "Notes".
- **Tune:** `studio/ttslint.py` checks every sentence for the voice it is meant for (digits, symbols, Roman Hindi,
  missing nukta, long sentences, over-long scenes, stock openers); Claude fixes the errors (two rounds at most).
  The check runs live while you edit the script.
- "Use in Create video" puts the script into the video form; "Save" keeps it in `<output>\scripts\`.
- From a terminal: `python -m studio.send --write --source <link or file> --topic "..." --minutes 4`.
- Measured: an 18-minute Hindi lecture (YouTube, auto-subtitles) → a 13-scene, about 4-minute script in about
  2 minutes, 23 lines of classroom talk removed, no pronunciation errors left.

### Which script gives the most natural voice

| Voice | Write | Why |
|---|---|---|
| Parler, Indic-TTS, Kokoro Hindi voices | **All Devanagari**, English words as they are said (लिमिट, फ़ंक्शन, एन सी ई आर टी) | these models read Devanagari; Latin words get mispronounced or skipped |
| Sarvam Hinglish (enhi) voices | Devanagari Hindi; English terms in Devanagari or Roman | Sarvam reads code-mixed text; Devanagari is the safe choice, Roman also works |
| English voices | English | |

For every voice: **no digits or symbols** (टू, बटा, की पावर, टेंड्स टू, एफ़ डैश एक्स), **nukta** for f/z sounds,
**commas where a teacher breathes** (especially before an answer: "जवाब है, टू एक्स"), "?" for questions, short
sentences (under ~20 words), and short scenes for Parler (under ~350 characters).

## Visuals: AI scenes, AI templates or text only

**AI scenes** (the default when the `claude` CLI is installed): after the voice and timing, Claude Code on this
PC writes the video's visuals as a web page with the scene kit (`studio/scenes/`): for maths and science a
presenter beside a chalkboard that works the steps on the sentences that say them, boxed formulas, number lines,
factor trees, plots, summary cards; for history, places and buildings the building itself, composed from
illustration primitives and toured with a camera as the narration names its parts (labelled "Illustrative
reconstruction"). Claude checks its own frames (`./check`: stills, page errors, layout audit) and fixes them,
then the page is recorded frame by frame in headless Edge (4 browsers, ~42 fps at 1080p) and encoded on the GPU.

- **Several Claude agents at once.** A longer video is cut into chapters of whole scenes (10 to 30 sentences
  each), and up to "Claude agents at once" (Settings, default 6) draw them at the same time, each on its own
  page with the same kit and the whole video's timing; the recorder switches page at each chapter's first
  sentence, so background, captions and progress bar run on without a seam. A short video (under about 20
  sentences) stays one page, drawn by one agent. More chapters than agents wait for a free one.
  Claude time for one page was about 2.5 min + 6 s a sentence (learnt in `stats.json`), so with 6 agents a
  5-minute video (61 sentences) needs about 3.5 min instead of 8.5, and an hour (about 720 sentences, 24
  chapters of 30) about 4 rounds of 5.5 min, ~22 min, instead of ~100. Each agent uses your Claude plan.
- **The stages overlap, chapter by chapter.** A chapter is drawn as soon as its scenes are voiced (it does not
  wait for the rest of the narration), and recorded as soon as it is drawn and the whole narration is timed,
  by up to 4 headless browsers in pieces of at most 1,200 frames. While Claude draws chapter 3, chapter 2 is
  being recorded; a long video takes about as long as its slowest stage, not the sum of all of them. The time
  estimate simulates this chapter by chapter.
- **Scene templates for long videos.** From "Long videos use scene templates from" (Settings, default 10
  minutes), or always with **AI templates**, Claude does not write the page: it fills in ready-made, tested
  templates (chalkboard steps, formula card, number line, factor tree, plot, building tour, timeline, flow,
  key points, summary card; `studio/scenes/TEMPLATES.md`) as JSON in one turn, with no tools and no checking
  rounds, and the app turns that into the page and checks it once. Chapters are then about 5 minutes of
  narration each. Short videos keep the free-form scenes.
- **Still frames are recorded once.** After each seek the recorder compares the page's visible state with the
  frame before (in the page, ~1-2 ms); an identical frame is repeated instead of captured again (~65 ms). AI
  pages step the presenter's idle motion (breathing, blinking, lips), camera drift and the progress bar at 12 a
  second, like hand-drawn animation, so frames between steps repeat. Measured on the Real Numbers and Qutub
  Minar pages: 25-32% of frames reused, recording 18-30% faster (without the stepping almost every frame
  differs). The log says how many frames were reused.
- If Claude cannot draw a chapter (an error, a usage limit), that chapter shows its scene headings and the rest
  of the video keeps its drawings; only if no chapter could be drawn is the video made with the text style. A
  chapter whose page breaks while it is being recorded is recorded again with its headings.
- Each chapter's `scene.js` is cached by its own scenes: the same script and format again costs no Claude time,
  and changing one scene re-draws only its chapter.
- Settings: the Claude CLI path, the model (default, Opus or Sonnet), agents at once, the length from which
  templates are used. Claude uses your Claude Code login.
- How it fits together: `studio/scenes/CONTRACT.md`; the kit API Claude gets: `studio/scenes/KIT.md`; the
  examples it learns from: `studio/scenes/examples/`. A chapter page can be watched by hand: open
  `<job>/visuals/ch01/index.html` in a browser (scrubber at the bottom); each chapter folder has Claude's full
  output in `claude.log`.

**AI templates**: the template mode above for any length: the fastest AI scenes.

**Text only**: the animated caption styles below, no Claude, fastest.

## Format

| Ratio | 1080p size | For |
|---|---|---|
| 9:16 | 1080 × 1920 | Reels, Shorts |
| 16:9 | 1920 × 1080 | YouTube |
| 1:1 | 1080 × 1080 | Square posts |
| 4:5 | 1080 × 1350 | Portrait posts |

720p halves the render time roughly; 24, 25, 30 or 60 fps (25 records 17% fewer frames than 30).

## Voices

| Engine | Where | Notes |
|---|---|---|
| **Sarvam Bulbul** | cloud | Needs an API key (Settings, or the `SARVAM_API_KEY` environment variable). `bulbul:v4-flash` personas (Hinglish `enhi`, Hindi, English) or `bulbul:v3` speakers; 11 Indian languages; pace 0.5–2. |
| **Kokoro** | local, CPU | Hindi voices (hf_alpha, hf_beta, hm_omega, hm_psi) go through the speech engine (numbers and English words prepared, loudness evened); English voices run on the engine Python. |
| **Indic Parler-TTS** | local, GPU | The most expressive local voice (Rohit, Divya, Aman, Rani); slower. Every scene is checked by Whisper and re-voiced up to 4 times if it drops words. Ignores pace. |
| **Indic-TTS** | local, CPU | AI4Bharat FastPitch en+hi: hindimale, hindifemale, male, female. |

The local engines are the reel pipeline's speech engine (`..\insta reel\_pipeline\speech_engine`, each
model in its own venv); its folder can be changed in Settings. **Preview voice** voices a short sample.

Sarvam voices 4 scenes at once ("Sarvam scenes at once" in Settings; lower it if Sarvam reports a rate
limit), in script order so the first chapters are ready first.

Voiced scenes are cached (`%LOCALAPPDATA%\VideoStudio\cache\voice`), keyed by engine, voice, pace and text:
rendering the same script again in another ratio, style or palette costs no voice time (and no Sarvam credits).

## Styles

- **Kinetic captions**: big bold words pop in as they are spoken; the current word sits on a coloured pill;
  slowly drifting colour background; progress bar on top. Best for reels.
- **Explainer slides**: a slide per scene with its heading; each sentence becomes a numbered card that slides
  in when it is spoken, the current one outlined.
- **Minimal karaoke**: one sentence at a time, centred, lit word by word.

Palettes: Aurora, Sunset, Ocean, Forest (dark), Paper, Candy (light). Optional handle/watermark at the bottom.

## Time estimates

Before you start, the Generate button shows the expected time per stage (Voice, Timing, Render, Finish).
While a job runs, the panel shows the finish time, time left and elapsed: the running stage blends its estimate
with its measured pace, and once the voice is done the render estimate is recomputed from the real narration
length. Each finished job updates the rates in `%LOCALAPPDATA%\VideoStudio\stats.json`, so estimates get
closer to this PC with use. Jobs run one at a time; more wait in a queue.

## CPU and GPU (GTX 1650, 4 GB)

| Stage | Runs on | Why |
|---|---|---|
| Indic Parler-TTS | **NVIDIA GPU** (CUDA, fp16) | the only voice model that gains from it; it fills 3.2–3.5 GB of the 4 GB |
| Whisper take check (Parler) | CPU (int8) | no VRAM left beside Parler |
| Kokoro, Indic-TTS | CPU | small models, ~0.4–0.5× real time on the CPU; most of their time is loading |
| Painting frames (QPainter) | CPU, **in parallel** | 4 painter processes on NVENC, 3 on x264 (`studio/render/__main__.py`) |
| Encoding | **NVENC on the NVIDIA GPU** (Settings > Video encoder: Auto), x264 if NVENC fails | |

Measured 2026-12-09, a 39 s kinetic 1080×1920 video (1,173 frames):

| Painters | x264 (CPU) | NVENC (GPU) |
|---|---|---|
| 1 | 18.8 s | 18.5 s |
| 3 | 13.6 s | 11.8 s |
| 4 | 13.7 s | **10.5 s** |

As found earlier for the reel pipeline (Remotion: NVENC saved 0.5 s of a 1.75 s encode, `--gl=angle` used
the AMD iGPU, not the NVIDIA card), the GPU alone barely helps a 2D render: painting frames is the cost, and
spreading it over cores is what pays. NVENC then helps because it frees those cores for painting. NVENC files
are ~45% larger at the same look (fine for reels). Putting Kokoro or Indic-TTS on CUDA would need a ~2.5 GB
CUDA build of torch in their venvs for little gain; not done.

## Output

Each video gets a folder under the output folder (default `Documents\Video Studio`):

    20261209-123751-<name>-9x16/
        <name>-9x16.mp4   thumb.jpg   script.txt   job.json   job.log   plan.json   voice/   audio/

`plan.json` holds every scene, sentence and word with its time; `job.log` has what ran.

## Settings

`%LOCALAPPDATA%\VideoStudio\settings.json` (outside the repo, because it holds the Sarvam key): output folder,
speech engine folder, FFmpeg path (auto-found otherwise), encoder (x264 on the CPU, or NVENC on the NVIDIA
GPU), theme.

## How it works

```
plain script ─ studio/script.py ─> scenes, sentences
   └─ voice (studio/tts: Sarvam HTTP | speech engine | Kokoro direct) ─> one WAV per scene (cached)
   └─ timing (studio/audio.py, timeline.py): FFmpeg normalises to 48 kHz mono; sentence starts are estimated
      from their lengths and snapped to the pauses in the voice; words spread by length ─> plan.json
   └─ render (python -m studio.render plan.json): QPainter paints each frame, piped to FFmpeg with the narration
   └─ finish: thumbnail, job.json, learnt rates
```

Tests: `.venv-app\Scripts\python -m unittest tests.test_studio -v`.
