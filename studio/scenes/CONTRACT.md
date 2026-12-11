# AI scene pages: the contract

Video Studio's "AI scenes" visuals: for each video, Claude Code (the `claude` CLI on this PC) writes a web page
that draws the explanation, timed to the narration; the app records that page frame by frame.

## Files of one video's page: `<job>/visuals/`

| File | Written by | What |
|---|---|---|
| `index.html` | app (from `studio/scenes/template.html`) | loads `kit.css`, `timing.js`, `kit.js`, `templates.js`, `scene.js`, in that order |
| `kit.js`, `kit.css` | app (copied from `studio/scenes/`) | the scene kit (global `K`) |
| `templates.js` | app (copied from `studio/scenes/`) | ready-made scene templates on top of the kit (template mode, `TEMPLATES.md`) |
| `timing.js` | app | `window.TIMING = {...}` below |
| `scene.js` | **Claude** | the video's visuals, written only with the kit API (`studio/scenes/KIT.md`); in template mode the app writes it from Claude's filled-in templates (`scenes.json`, `studio/templates.py`) |

`window.TIMING` (seconds; the narration is the clock):

```js
{
  width: 1920, height: 1080, fps: 30, duration: 87.4, ratio: "16:9",
  title: "Real Numbers: Class 10, Chapter 1",  // "" if none; then title_end = 0
  title_end: 2.2,                              // the title card ends here
  header: "Maths · Real Numbers",              // breadcrumb top-left ("" = none)
  handle: "@explainyy__",                      // brand top-right ("" = none)
  palette: "night",                            // kit palette id
  ambient_fps: 12,                             // optional: the presenter's idle motion steps at this rate (template
                                               //   pages), so frames between steps are identical and recorded once
  outline: ["...", ...],                       // optional, while drawing: one line per scene of the whole video
  scenes: [ { index: 0, heading: "Real Numbers क्या हैं?", start: 2.2, end: 9.8,
              sentences: [ { text: "...", start: 2.2, end: 5.1,
                             words: [ { text: "Number", start: 2.2, end: 2.5 }, ... ] } ] } ]
}
```

## Runtime contract (what the recorder relies on)

- The page is opened at exactly `width` x `height` CSS pixels, device scale 1, from a `file://` URL. No network:
  everything is in these files (fonts are system fonts: Segoe UI, Nirmala UI for Devanagari, Cambria Math).
- `window.__ready`: a Promise, resolved once fonts are loaded and `scene.js` has built everything.
- `window.__seek(t)`: puts the page in its exact state at time `t` (seconds) and returns a Promise resolved
  when that state is laid out. It is a pure function of `t`: seeking to any time, in any order, gives the same
  picture. No CSS animations or transitions, no `Date.now()`, no unseeded `Math.random()`, no timers.
- `window.__errors`: an array; the kit pushes every `window.onerror` / unhandled rejection / kit misuse
  message into it. The app treats a non-empty array as a broken page.
- `window.__duration`: `TIMING.duration`.
- The kit draws on its own: background, header, handle, progress bar and the caption bar (the sentence being
  spoken), so `scene.js` only adds the explanation.

While a chapter is being drawn, the rest of the video may not be voiced yet (`studio/jobs.py` draws each chapter
as soon as its scenes are timed): its `timing.js` then holds the scenes only up to the chapter's last, a
provisional `duration` and the `outline`. Times never move: a scene's times depend only on the scenes before it.
Before the chapter is recorded the app rewrites `timing.js` with the whole video's timing (`visuals.write_timing`).

## Recorder: `studio/render/browser.py`

Headless Edge (or Chrome) over the DevTools protocol (a stdlib websocket client, no new dependencies),
several browser processes in parallel, each recording a frame range to a video-only segment through FFmpeg
(NVENC or x264, `encoder_args()` in `studio/render/__main__.py`). `studio/render/__main__.py` uses it when the
plan has `"visuals": "<path to visuals/index.html>"`; segments, the join, the narration and the `@@PROGRESS` /
`@@DONE` lines are the same as for the Qt styles. Stills: `python -m studio.render plan.json --png out.png
--preview T` works for HTML plans too (Claude uses it to look at its own frames).

## Chapter pages (long videos): `plan["pages"]`

A long video can be written by several Claude agents in parallel, one page per chapter, each in its own folder
(`<job>/visuals/chNN/`: `index.html`, `kit.js`, `kit.css`, `timing.js`, its own `scene.js`). Every chapter page
has the same kit and the **same full `TIMING`** (global times, all scenes), so the background, header, handle,
progress bar and captions are identical across pages; each `scene.js` only draws its own chapter's explanation
(its scenes' `K.S(i, j)` are global scene indices). The plan lists them, sorted by start:

```json
"pages": [{"index": "<abs path>/ch01/index.html", "start": 0.0}, {"index": "<abs path>/ch02/index.html", "start": 41.7}]
```

The page for time `t` is the last entry with `start <= t` (`browser.page_for(plan, t)`); the first start is 0.0.
`"visuals"` stays set (to the first page), and without `"pages"` the one `"visuals"` page draws everything.
The recorder switches pages in the same browser tab when a frame range crosses a chapter start (`Recorder.load`:
the new page's `__ready` is awaited and checked like the first; the old page's errors do not count; about 0.1 s
per switch at 1920x1080), so a chapter's page is seeked only to times from its start up to the next page's start
(what it draws outside that span never shows). Stills and `--png --preview T` use the page for each time; with chapter pages, an
error names its chapter folder (`ch03: ...`).
