# Scene templates (JSON)

You fill in ready-made, tested scene templates. Answer with ONE JSON object:

```json
{"items": [ITEM, ITEM, ...]}
```

- An ITEM is one template: `{"t": "<template>", "at": R, ...fields}`. It shows from `at` until the next item starts
  (one item on screen at a time; the caption bar already shows the spoken sentence).
- R (a time) = `[scene, sentence]`, or `[scene, sentence, "word"]` to time it to the first word of that sentence
  starting with those letters (copy the letters exactly from the narration, in its script). Use real scene numbers.
  Every part (line, mark, point, stop, pin) has its own `at`: it appears when the narrator says it.
- Give every scene at least one item, usually starting at `[scene, 0]`; change the picture every 1-3 sentences.
- A presenter beside the board is added automatically for maths templates (board, formula, numberline, tree, plot).
  Consecutive `board` items share one chalkboard (each new item is a new page).
- On-screen text is short (keywords, numbers, formulas, labels) in Roman letters (English or Hinglish).
- TeX in `x`, `tex`, `head` fields and inside `$...$` in text; in JSON write each backslash twice: `"\\frac{a}{b}"`,
  `"\\sqrt{2}"`, `"\\times"`, `"\\Rightarrow"`, `"\\text{ ya }"`.
- `?` = optional. Lists: at most the number shown.

| t | fields |
|---|---|
| `title` | `text`, `sub?`, `kicker?` (tiny line above) — a scene opener or heading card |
| `board` | `title?`, `lines` ≤12: `{x: TeX, at, note?, hl?: true (boxed answer), page?: true (new page first)}` — worked steps |
| `formula` | `title?`, `tex`, `sub?`, `subAt?` — one boxed rule or result |
| `numberline` | `title?`, `from`, `to`, `step?`, `marks` ≤8: `{v, label, at}`; `v` a number or `"sqrt(2)"` |
| `tree` | `title?`, `n` (whole number), `then?` (R for "n = 2^2 × 5 × 7", computed for you) |
| `plot` | `title?`, `x: [min, max]`, `y?: [min, max]`, `curves` ≤3: `{fn, label, at}`, `dots?` ≤6: `{x, y?, label, at}`, `xlabel?`, `ylabel?` |
| `building` | `kind`, `name?`, `color?`, `accent?`, `dome?`, `minarets?`, `tiers?`, `stops` ≤12: `{at, focus}`, `pins` ≤8: `{part, label, sub?, at}` |
| `timeline` | `title?`, `events` ≤6: `{year, label, at}` — only dates the narration says |
| `flow` | `title?`, `steps` ≤6: `{text, at}` — a process, cause → effect |
| `points` | `title?`, `items` ≤6: `{text, at}` — numbered key points |
| `cards` | `title?`, `items` ≤4: `{head: TeX, text, at}` — big symbol/number + a few words |
| `compare` | `title?`, `left: {head, at?, items ≤5: [{text, at}]}`, `right: {...}` — A vs B |
| `summary` | `title?` (default "Yaad rakho"), `items` ≤6: `{text, at}` — the recap at the end of a topic |

- `fn` (plot): only numbers, `x`, `+ - * / ^ ( )`, `sqrt sin cos tan abs exp ln log pi`, e.g. `"5*x^2 + 2*x + 1"`.
- `building.kind`: `mughal_tomb` (Taj, Humayun's tomb) | `fort` | `temple` (Nagara shikhara) | `stupa` | `pyramid` |
  `minar` (Qutub Minar) | `palace` (Hawa Mahal) | `house` | `bridge`. `color`/`accent`: `marble white sandstone red
  stone sand brick gold pink grey ochre blue` or `#RRGGBB`. `dome`: `onion hemisphere ribbed none`.
  `minarets`: 0, 2 or 4. `tiers`: storeys/arches (minar 5, palace rows, bridge arches). `focus` and `part`:
  `whole dome minaret gate base top`. It is labelled "Illustrative reconstruction" for you.

## One example per template

```json
{"t": "title", "at": [0, 0], "text": "Equations of Motion", "sub": "constant acceleration", "kicker": "Part 3"}
{"t": "board", "at": [4, 0], "title": "Car from rest", "lines": [
  {"x": "u = 0,\\ a = 3,\\ t = 4", "at": [4, 1], "note": "given"},
  {"x": "v = u + at = 12\\text{ m/s}", "at": [4, 2, "v"], "hl": true},
  {"x": "s = ut + \\frac{1}{2}at^2", "at": [4, 3], "page": true}]}
{"t": "formula", "at": [5, 0], "title": "Third equation", "tex": "v^2 - u^2 = 2as", "sub": "time nahi chahiye", "subAt": [5, 1]}
{"t": "numberline", "at": [0, 1], "from": -2, "to": 3, "marks": [{"v": 0.75, "label": "3/4", "at": [0, 1]}, {"v": "sqrt(2)", "label": "\\sqrt{2}", "at": [0, 2]}]}
{"t": "tree", "at": [1, 2], "title": "Prime factorisation", "n": 140, "then": [1, 3]}
{"t": "plot", "at": [3, 2], "title": "x vs t", "x": [0, 4], "curves": [{"fn": "5*x^2 + 2*x + 1", "label": "x = 5t^2 + 2t + 1", "at": [3, 2]}], "dots": [{"x": 2, "label": "t = 2", "at": [3, 3]}], "xlabel": "t", "ylabel": "x"}
{"t": "building", "at": [0, 0], "kind": "mughal_tomb", "name": "Taj Mahal, Agra", "color": "marble", "dome": "onion", "minarets": 4,
  "stops": [{"at": [1, 0, "dome"], "focus": "dome"}, {"at": [1, 2], "focus": "minaret"}, {"at": [2, 0], "focus": "whole"}],
  "pins": [{"part": "dome", "label": "Onion dome", "sub": "white marble", "at": [1, 0, "dome"]}, {"part": "minaret", "label": "Minar", "at": [1, 2]}]}
{"t": "timeline", "at": [6, 0], "title": "Kab bana", "events": [{"year": "1632", "label": "Kaam shuru", "at": [6, 0]}, {"year": "1653", "label": "Poora", "at": [6, 1]}]}
{"t": "flow", "at": [2, 0], "title": "Solar cell", "steps": [{"text": "Sunlight", "at": [2, 0]}, {"text": "Electrons move", "at": [2, 1]}, {"text": "DC current", "at": [2, 2]}]}
{"t": "points", "at": [7, 0], "title": "Kab use karein", "items": [{"text": "Constant acceleration", "at": [7, 0]}, {"text": "Seedhi line", "at": [7, 1]}]}
{"t": "cards", "at": [5, 0], "items": [{"head": "\\frac{p}{q}", "text": "Rational", "at": [5, 0]}, {"head": "\\sqrt{2}", "text": "Irrational", "at": [5, 1]}]}
{"t": "compare", "at": [1, 0], "title": "Distance vs Displacement", "left": {"head": "Distance", "items": [{"text": "Poora path", "at": [1, 0]}]}, "right": {"head": "Displacement", "at": [1, 1], "items": [{"text": "Shortest path", "at": [1, 1]}]}}
{"t": "summary", "at": [9, 0], "items": [{"text": "$v = u + at$", "at": [9, 0]}, {"text": "$s = ut + \\frac{1}{2}at^2$", "at": [9, 1]}]}
```
