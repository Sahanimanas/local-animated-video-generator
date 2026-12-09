# Video Studio

A plain script in, a narrated, animated video out, in the aspect ratio you choose.

    run.bat                 the app window
    run.bat --browser       the same UI in your browser (http://127.0.0.1:<port>/)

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

## Format

| Ratio | 1080p size | For |
|---|---|---|
| 9:16 | 1080 × 1920 | Reels, Shorts |
| 16:9 | 1920 × 1080 | YouTube |
| 1:1 | 1080 × 1080 | Square posts |
| 4:5 | 1080 × 1350 | Portrait posts |

720p halves the render time roughly; 24, 30 or 60 fps.

## Voices

| Engine | Where | Notes |
|---|---|---|
| **Sarvam Bulbul** | cloud | Needs an API key (Settings, or the `SARVAM_API_KEY` environment variable). `bulbul:v4-flash` personas (Hinglish `enhi`, Hindi, English) or `bulbul:v3` speakers; 11 Indian languages; pace 0.5–2. |
| **Kokoro** | local, CPU | Hindi voices (hf_alpha, hf_beta, hm_omega, hm_psi) go through the speech engine (numbers and English words prepared, loudness evened); English voices run on the engine Python. |
| **Indic Parler-TTS** | local, GPU | The most expressive local voice (Rohit, Divya, Aman, Rani); slower. Every scene is checked by Whisper and re-voiced up to 4 times if it drops words. Ignores pace. |
| **Indic-TTS** | local, CPU | AI4Bharat FastPitch en+hi: hindimale, hindifemale, male, female. |

The local engines are the reel pipeline's speech engine (`..\insta reel\_pipeline\speech_engine`, each
model in its own venv); its folder can be changed in Settings. **Preview voice** voices a short sample.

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
