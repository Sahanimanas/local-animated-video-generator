# Animated Video Generator

A Windows desktop app that makes narrated, animated explainer videos on your own PC, offline. You write
a script (what the narrator says, the caption, and what appears on screen, sentence by sentence); the
app narrates it with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) and draws it with
[Manim](https://www.manim.community/), host character included.

It is a front end for an existing video engine (`engine/`), which it runs unchanged.

![Script editor](docs/screenshots/03-script-segments.png)

| | |
|---|---|
| ![Generate, rendering](docs/screenshots/09-generate-rendering.png) | ![Voice](docs/screenshots/07-voice.png) |
| ![Visual pieces](docs/screenshots/03b-script-pieces.png) | ![Doctor](docs/screenshots/11-doctor.png) |

More in [`docs/screenshots/`](docs/screenshots).

## Setup

Needs Windows 10 or 11 and Python 3.10 to 3.13 (3.11 is what it is tested with).

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

This makes two virtual environments:

| Folder | What | Size |
|---|---|---|
| `.venv-app` | the window: PySide6 only | ~700 MB |
| `.venv-engine` | the engine: torch (CPU build), manim, kokoro, soundfile | ~1 GB |

Already have a Python with manim and kokoro (for example the engine's own `.venv`)? Use it instead of
building `.venv-engine`:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -EnginePython "C:\path\to\.venv\Scripts\python.exe"
```

It is recorded in `.engine-python`; Settings in the app can change it later. Other options:
`-EngineOnlyExisting` (no engine venv; choose one in Settings), `-DownloadModel` (fetch the Kokoro model,
~330 MB, now rather than on the first narration), `-Python <python.exe>` (the Python to build the venvs with).

The first narration with a voice downloads it from Hugging Face (the model once, ~330 MB, then ~0.5 MB a
voice). After that everything works offline.

## Running

Double-click `run.bat`, or:

```powershell
powershell -ExecutionPolicy Bypass -File start.ps1            # no console
powershell -ExecutionPolicy Bypass -File start.ps1 -Console   # with a console, for debugging
.venv-app\Scripts\python -m app C:\path\to\a\project          # open a project straight away
```

Then, in the app:

1. **Projects**: *New project* starts from a sample script (the host says hello, a title card, two
   narrated segments, a summary). *Open folder* opens any folder with a `script.json`.
2. **Script**: edit the video's settings and its segments (below).
3. **Voice**: pick a Kokoro voice and speed; *Preview voice* says one sentence.
4. **Generate**: *Narrate*, then *Render preview* (480p, 15 fps, fast), then *Render final* (720p or
   1080p). Progress, the engine's log and Cancel are on the same page; a failure says what went wrong and
   what to do. The script is saved before every run.
5. **Preview**: plays the project's videos; *Open output folder* shows the files.
6. **Doctor**: checks the engine Python, its packages, the fonts (as Manim sees them) and the Kokoro model,
   with a fix for anything missing.

Keyboard: `Ctrl+1` to `Ctrl+7` switch pages, `Ctrl+S` saves, `Ctrl+N` / `Ctrl+O` new and open,
`Ctrl+Shift+N` narrates, `Ctrl+R` renders the preview, `Esc` cancels a run, `Ctrl+I` opens Insert piece,
`Alt+Up` / `Alt+Down` move a segment, `Ctrl+D` duplicates it. In the JSON editors Tab indents; `Esc` then
Tab leaves the editor.

Rough timings on a laptop CPU: narration about 25 s for the 45 s sample; a 480p preview about 35 s;
scenes with characters render every frame, so 720p takes about 5 minutes per minute of video.

## Projects

A project is a folder:

```
my-video/
  script.json        the script
  logo.png           optional: top-right corner of the video (Script > Logo)
  audio/script/      narration: a WAV per segment, durations.json, cues.json, app-manifest.json
  output/            finished videos: my-video_480p.mp4, my-video_720p.mp4, ...
  build/             Manim's working files; safe to delete (Settings > Delete build files)
```

## How a script works

```json
{
  "concept": "The Pythagorean theorem",
  "header": "The Pythagorean theorem",
  "language": "english",
  "voice": "af_heart",
  "speed": 0.95,
  "font": "Segoe UI",
  "brand": "My School",
  "segments": [
    { "id": "s02_rule",
      "say": ["In a right triangle, the longest side is called the hypotenuse.",
              "Square each of the two shorter sides, and add them.",
              "The total is the square of the hypotenuse."],
      "show": "Square the two shorter sides and add them: you get the square of the hypotenuse",
      "layout": "stack",
      "visual": [
        {"t": "text", "text": "The longest side is the hypotenuse, c", "color": "muted", "at": 0},
        {"t": "chips", "items": [["a", "blue"], ["b", "orange"], ["c", "green"]], "at": 1},
        {"t": "math", "text": "a² + b² = c²", "color": "blue", "size": 60, "box": true, "at": 2}
      ] }
  ]
}
```

- **Script settings**: `header` is the small text top left; `brand` the words beside the logo top right
  (both app additions the engine reads through `runner/app_scene.py`); `voice` and `speed` drive Kokoro
  (`speed` is an app addition too); `font` is the font for words: **Segoe UI** for English and Hinglish in
  Roman letters, **Nirmala UI** for Devanagari. Formulas are always Cambria Math.
- **A segment** is one stretch of narration with its own caption (`show`) and pieces (`visual`).
  `say` is a list of sentences, written one per line in the editor. Write numbers as words ("twenty
  five") so the narrator reads them right.
- **Pieces appear on sentences.** Every piece has `"at"`: the sentence it appears on, `0` being the
  segment's first. The editor shows each segment's sentence numbers beside the narration. Keys ending in
  `_at` (`sub_at`, `roots_at`, ...) bring a later part of a piece in on a later sentence; `steps`, `cards`,
  `roadmap`, `crew`, `people` and `board` take a list in `"at"`, one sentence per item. Narration records
  where each sentence really starts (`cues.json`), so pieces land on the word.
- **Layout**: `stack` (one under another), `split` (the first piece on the left, the rest on the
  right), `row` (side by side). `tail` is the pause after the narration (default 0.35 s); `"keep": true`
  carries the pieces into the next segment.
- **Colours**: `ink`, `muted`, `blue`, `orange`, `green`, `amber`, `violet`, `night`, or `#RRGGBB`.

The editor checks the script as you type (the Problems tab), with the same rules the engine needs:
errors block a render, warnings do not. *Insert piece* adds a working template of any piece.

### Pieces

| Group | Pieces |
|---|---|
| Words and formulas | `title` (opening card), `math` (a formula, written), `text`, `chips` (a row of tags), `steps` (numbered, one a sentence), `cards` (summary cards), `roadmap` (stops joined by a growing line) |
| Graphs and figures | `graph` (y = ax² + bx + c with its roots), `rect`, `area` (area model of two brackets), `path`, `pole`, `teams`, `journey`, `stream`, `glyph` (letters as outlines), `bezier` |
| Worked examples (fixed numbers) | `throw`, `profit`, `dish`, `bridge` |
| Characters and scenes | `host` (Riya: wave, point, cheer; her lips follow the narration), `crew` (people at work), `people` (the people in a word problem), `board` (Riya working steps out on a chalkboard), `park`, `rooftop`, `bridge_scene`, `shop`, `desk` |

The characters for `crew` and `people` are read from the engine's `CAST`: riya, ramesh, engineer,
architect, economist, programmer, rohan, mother, aman. Scenes take `"labels"` to change their on-screen
words (for another language). The exact keys of each piece are in its template (Insert piece) and in
`app/core/pieces.py`.

### Voices

Kokoro voices, grouped by language in the Voice page; the first letter of the id is the language:
`a` American English (`af_heart`, `am_michael`, ...), `b` British English (`bf_emma`, ...), `h` Hindi
(`hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`), and Spanish, French, Italian and Portuguese voices.
Changing the voice, the speed or a sentence re-narrates exactly the segments it affects (the app keeps a
manifest of what each WAV was made from).

## How it fits together

```
app/core/     standard library only: script model and validation, piece catalogue, voices,
              narration bookkeeping, progress parsing and failure messages
app/ui/       PySide6: the window, pages, the job runner (QProcess), theme and icons
runner/       runs inside the engine Python:
  app_scene.py      AppExplainer(Explainer): reads <project>/script.json and audio, draws the
                    project's logo and brand words; prints progress markers
  narrate.py        runs engine/tts_kokoro.py for a project (output folder and speed redirected)
  preview_voice.py  one sentence with a voice
  doctor_check.py   packages, fonts, Kokoro model
  manim.cfg         a shorter Manim log (renders run from this folder)
engine/       the video engine, copied unchanged: explainer.py, characters.py, look.py, tts_kokoro.py
```

The GUI never imports manim or torch: every narration, render, voice preview and check is a separate
process on the engine Python, so the window stays responsive, a run can be cancelled (the whole process
tree is stopped), and the engine can live in any interpreter.

## Syncing the engine

The engine is developed in another repository and is copied here unchanged. To pick up its changes:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\sync-engine.ps1
powershell -ExecutionPolicy Bypass -File scripts\sync-engine.ps1 -Source D:\somewhere\video
```

The default source is `C:\Users\HP\Desktop\brainwave\skolar-platform\design\ai-tutor\video`. It records
where and when in `engine/SOURCE.txt`. Never edit the files in `engine/`: anything the app needs goes in
`runner/` (a subclass, or a wrapper that redirects module globals). After a sync, run the tests below;
`test_every_engine_piece_is_in_the_catalogue` fails when the engine has gained a piece the Insert menu
does not offer yet (the app still accepts it, with a warning). New characters are picked up by
themselves.

`runner/app_scene.py` repeats the body of `Explainer.setup()` with the project's paths, so if a sync
changes `setup()`, mirror the change there.

## Tests

```powershell
.venv-app\Scripts\python -m unittest discover -s tests -p "test_*.py"   # no engine needed, a second
.venv-app\Scripts\python tests\e2e.py          # sample project -> narrate (af_heart) -> 480p -> checks the mp4
.venv-app\Scripts\python tests\screenshots.py [project] [--live-render]   # docs/screenshots/*.png
```

`e2e.py` and `screenshots.py` run headless (`QT_QPA_PLATFORM=offscreen`); set `QT_QPA_FONTDIR` to
`C:\Windows\Fonts` so the offscreen screenshots have fonts. Their work lands in `tests/_work/` (ignored).

## Troubleshooting

- **"The engine Python was not found"**: run `setup.ps1`, or set the path in Settings.
- **A package is missing**: the Doctor names it and the pip command.
- **Text in the video uses the wrong font**: install Segoe UI, Nirmala UI and Cambria Math (they ship
  with Windows); the Doctor checks them as Manim sees them.
- **"A file is in use"**: close the video in other players; the app stops its own player before a render.
- **Narration download fails**: the first use of a voice needs the internet once.
