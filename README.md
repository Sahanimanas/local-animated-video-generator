# Animated Video Generator

A Windows desktop app that makes narrated, animated explainer videos on your own PC, offline. You write
a script (what the narrator says, the caption, and what appears on screen, sentence by sentence); the
app narrates it with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) and draws it with
[Manim](https://www.manim.community/), host character included.

It is a front end for an existing video engine (`engine/`), which it runs unchanged.

It is growing into a documentary engine (Blender 3D scenes, flowcharts, ComfyUI stills, all timed to
the narration and put together by FFmpeg): the plan and its progress are in
[`docs/ROADMAP.md`](docs/ROADMAP.md).

![Main window](docs/screenshots/02-main-light.png)

| | |
|---|---|
| ![Start screen](docs/screenshots/01-start.png) | ![Dark](docs/screenshots/03-main-dark.png) |
| ![Rendering, with the Output panel](docs/screenshots/04-output-running.png) | ![Check Setup](docs/screenshots/07-check-setup.png) |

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

It is recorded in `.engine-python`; Tools > Options in the app can change it later. Other options:
`-EngineOnlyExisting` (no engine venv; choose one in Tools > Options), `-DownloadModel` (fetch the Kokoro model,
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

The window is a plain Windows 11 tool (Qt's native `windows11` style, following the Windows light or
dark setting; View > Theme overrides it):

- **Start screen** (no project open): *New project...* starts from a sample script (the host says hello, a
  title card, two narrated segments, a summary); *Open project...* opens any folder with a `script.json`;
  Recent lists the last projects by title, folder and date (right-click to open in Explorer, copy the path
  or remove one from the list).
- **Segments** (left): the segments in order with their sentence numbers and piece counts; a mark shows
  segments with problems. The small toolbar under it adds, duplicates, moves and deletes (also in Edit).
- **Editor** (centre): the *Segment* tab (id, layout, tail, keep; the narration, one sentence per line, with
  each sentence's number in the gutter; the caption; the pieces as JSON with *Insert Piece* and *Format*),
  *Raw JSON* (the whole script) and *Problems*.
- **Right pane**: the last render in a player, the video's settings (title, header, corner text, logo,
  language, caption font) and the voice (speed, a sample sentence to play). The voice itself is picked in
  the toolbar.
- **Render** menu and toolbar: *Narrate*, *Render Preview* (480p, 15 fps), *Render Final* (720p or
  1080p, Render > Final Quality), *Stop*. The script is saved before every run. Progress is in the status
  bar; the **Output** panel (View > Output) opens when a job starts and shows a line as each segment starts and
  finishes, plus warnings and errors. *Show Full Log* (its right-click menu, or View) shows everything the
  engine printed. A failure says what went wrong and what to do.
- **Tools**: *Check Setup* (the engine Python, its packages, the fonts as Manim sees them, the Kokoro
  model, each with a fix) and *Options* (engine Python, theme, final quality, deleting a project's build
  files or narration).

Keyboard: `Ctrl+N` / `Ctrl+O` / `Ctrl+S` new, open, save; `Ctrl+Shift+N` narrate; `F5` render preview;
`Ctrl+F5` render final; `Shift+F5` stop; `Ctrl+Shift+A` add a segment, `Ctrl+D` duplicate, `Ctrl+Del`
delete, `Alt+Up` / `Alt+Down` move; `Ctrl+I` insert a piece; `Ctrl+Shift+U` the Output panel; `F1` this
file. In the JSON editors Tab indents and `Esc` moves on.

Rough timings on a laptop CPU: narration about 25 s for the 45 s sample; a 480p preview about 35 s;
scenes with characters render every frame, so 720p takes about 5 minutes per minute of video.

## Projects

A project is a folder:

```
my-video/
  script.json        the script
  logo.png           optional: top-right corner of the video (right pane, Logo)
  audio/script/      narration: a WAV per segment, durations.json, cues.json, app-manifest.json
  output/            finished videos: my-video_480p.mp4, my-video_720p.mp4, ...
  build/             Manim's working files; safe to delete (Tools > Options > Delete Build Files)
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

Kokoro voices, grouped by language in the toolbar's Voice box; the first letter of the id is the language:
`a` American English (`af_heart`, `am_michael`, ...), `b` British English (`bf_emma`, ...), `h` Hindi
(`hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`), and Spanish, French, Italian and Portuguese voices.
Changing the voice, the speed or a sentence re-narrates exactly the segments it affects (the app keeps a
manifest of what each WAV was made from).

## How it fits together

```
app/core/     standard library only: script model and validation, piece catalogue, voices,
              narration bookkeeping, progress parsing and failure messages
app/ui/       PySide6: main_window (menus, toolbar, panes, Output, status bar), start, segments,
              editor, sidepanel, dialogs (New Project, Check Setup, Options), jobs (QProcess),
              theme (native windows11 style, light/dark, brand accent) and icons
runner/       runs inside the engine Python:
  app_scene.py      AppExplainer(Explainer): reads <project>/script.json and audio, draws the
                    project's logo and brand words; prints progress markers
  narrate.py        runs engine/tts_kokoro.py for a project (output folder and speed redirected)
  preview_voice.py  one sentence with a voice
  doctor_check.py   packages, fonts, Kokoro model; Blender, FFmpeg, GPU, free disk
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

`e2e.py` and `screenshots.py` draw the real window off screen (`WA_DontShowOnScreen`), so nothing pops up
and the native style is what gets tested. `screenshots.py` takes a project folder (one with a render, for
the player); `--live-render` starts a 480p render and stops it part-way for the Output panel shot. Their
work lands in `tests/_work/` (ignored).

## Troubleshooting

- **"The engine Python was not found"** (the status bar says *Engine: not found*): run `setup.ps1`, or set
  the path in Tools > Options.
- **A package is missing**: Tools > Check Setup names it and the pip command.
- **Text in the video uses the wrong font**: install Segoe UI, Nirmala UI and Cambria Math (they ship
  with Windows); Tools > Check Setup checks them as Manim sees them.
- **"A file is in use"**: close the video in other players; the app lets go of it before a render.
- **Narration download fails**: the first use of a voice needs the internet once.
