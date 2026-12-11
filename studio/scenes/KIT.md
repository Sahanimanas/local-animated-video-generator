# Scene kit (`K`): writing `scene.js`

You write ONE file, `scene.js`, that draws the explanation of a narrated video with the global `K`. The kit
already draws the background, the header (top-left), the handle (top-right), the progress bar, the title card
(until `TIMING.title_end`) and the **caption bar** (the sentence being spoken, bottom). You add what explains it.

## Rules

1. Use only the `K` API below, plus plain DOM/SVG placed inside kit containers (`K.svg`, `K.world`, `K.el`).
   No network, no libraries, no `<img>` URLs, no `Date.now()`, no unseeded `Math.random()` (use `K.rand(seed)`),
   no timers, no CSS animations or transitions. The page is recorded frame by frame by seeking to any time.
2. **Every time comes from the narration**: `K.S(scene, sentence)`, `K.E(scene, sentence)`,
   `K.findWord(scene, sentence, "word")` (+/- a little). Never hard-code seconds.
3. Something appears when the narrator says it. An element leaves at the start of the next scene unless you
   give `until` or `keep: true`. If an element must stay through a later scene, use `keep` and `until`.
4. Keep everything inside `K.layout.main` (never under the caption bar, never over the header). Split space with
   `K.stack` / `K.row` / `K.pair` so things cannot overlap; size text with `K.landscape` / `K.portrait` in mind.
5. On-screen words are short: keywords, formulas, labels. The caption bar already shows the full sentence.
   At most ~6 board lines per page (`board.clear(t)` for a new page).
6. Maths in strings is TeX-lite; in JS strings write backslashes twice: `"a^2 \\times b"`.
7. Illustrations of real places or past events are reconstructions: add `K.art.label()`. Never invent facts.
8. Units: `K.u` = 1 design pixel (stage is designed at 1080 for its short side). Sizes you pass to kit functions
   (`size`, `len`, ...) are already in these units; raw coordinates for boxes are stage pixels (use regions).

## Time and space

```js
K.W, K.H, K.u, K.portrait, K.landscape, K.duration, K.timing   // TIMING as given
K.S(i, j)        // start of sentence j of scene i (seconds)      K.E(i, j) its end; K.E(i) end of scene i
K.scene(i)       // {start, end, heading, sentences}
K.findWord(i, j, "photons")   // start of the first word in sentence j that begins with this text
K.word(i, j, k)  // start of word k
K.layout.main / .header / .caption / .stage   // regions {x, y, w, h, cx, cy, r, b} in stage px
K.split()        // {board, presenter, aside, stacked}: presenter left + board right (landscape/square),
                 //   board on top + presenter bottom-left + `aside` bottom-right (portrait)
K.stack(box, [0.2, 0.8], gap?)   // regions top to bottom      K.row(box, [1, 2], gap?)  left to right
K.pair(box, [1, 1], gap?)        // side by side in landscape, stacked otherwise
K.box(fx, fy, fw, fh)            // a region by fractions of main
K.region(x, y, w, h)
K.progress(t, at, dur, "inOut")  // 0..1 eased; K.ease.{linear,in,out,inOut,outBack}; K.lerp; K.clamp
K.every(t => { ... })            // your own per-frame code (pure function of t)
K.ambient(t)     // t stepped at TIMING.ambient_fps (12 a second): use it for idle motion (sway, scrolling, weather)
                 //   so frames between steps are identical and recorded once; hide what is not shown (opacity 0)
```

## Timeline options (accepted by every component)

`{ at, until, keep, enter, exit, dur }` with `enter`: `"fade" | "up" | "down" | "left" | "right" | "pop" | "wipe" | "draw" | "none"`,
`exit`: `"fade" | "none"`. `K.reveal(el, at, "up")` / `K.show(el, {at, ...})` time any element you made.
`K.draw(elOrSelector, at, dur)` draws SVG strokes on one after another, then fades their fills in.

## Text

```js
K.heading("Zero-product rule", { at: K.S(1, 0), box: right, sub: "small line under it", size: 58 });
K.text("Area $= \\pi r^2$", { at, box, x, y, w, size: 40, color: "yellow", align: "left", weight: 800, bg: true });
K.formula("pq = 0 \\Rightarrow p = 0 \\text{ ya } q = 0", { at, box, y, size: 78, sub: "1 quadratic → 2 linear", subAt });
K.steps(["a × c nikaalo", "Do numbers: product = ac", "Middle term split"], { at: [t1, t2, t3], box, size: 42, colors });
K.cards([["ac", "Product ac, sum b", "blue"], ["split", "Middle term todo", "green"]], { at: [t1, t2], box, width: 380, headSize: 58 });
K.chips([["a = 2", "blue"], ["b = -5", "pink"]], { at: [t1, t2], box, y, size: 38 });
K.callout("Yahan dhyan do!", { at, x, y, color: "yellow", w: 520 });
K.math("x^2 + 1")   // an inline element; text with "$...$" in any component is set as maths
```
Colours: `"blue" "pink" "yellow" "orange" "green" "red" "text" "muted"` or any CSS colour.
TeX-lite: `^` `_` with `{}` groups, `\\frac{a}{b}`, `\\sqrt{x}`, `\\times \\cdot \\pm \\div \\Rightarrow \\to \\neq \\le \\ge
\\approx \\pi \\theta \\alpha \\beta \\Delta \\infty \\angle \\triangle \\therefore \\because`, `\\text{words}`,
`\\color{red}{x}`, `\\box{x}`. Single letters become italic variables; `-` becomes a minus.

## Presenter and chalkboard (the maths explainer look)

```js
const sp = K.split();
K.presenter({ at: K.S(0, 0), keep: true, box: sp.presenter,      // one presenter for the whole video
  poses: [{ at: K.S(0, 0), pose: "wave" }, { at: K.S(1, 0), pose: "point" }, { at: K.S(3, 1), pose: "cheer" }] });
// poses: idle, point (towards the board), wave, think, explain, cheer. Mouth follows the narration, eyes blink.
const b = K.board({ at: K.S(1, 0), box: sp.board });               // leaves at the next scene (or until / keep)
b.line("2x^2 - 5x + 3 = 0", K.S(1, 0) + 0.5, { note: "a = 2, b = -5" });   // written left to right
const k = b.line("(2x - 3)(x - 1) = 0", K.S(1, 2), { color: "yellow", size: 50 });
b.box(k, K.S(1, 2) + 1.5);        // frame the answer
b.clear(K.S(1, 3));               // a new page: later lines start at the top
```

## Diagrams

```js
K.numberLine({ at, box, from: -2, to: 3, step: 1, marks: [{ value: Math.SQRT2, label: "√2", at: t2, color: "pink" }] });
K.plot({ at, box, xr: [-1, 4], yr: [-2, 6], fn: x => x * x - 3 * x + 2, label: "y = x² − 3x + 2",
         dots: [{ x: 1, y: 0, label: "1", at: t3 }, { x: 2, y: 0, label: "2", at: t3 + 0.5 }] });   // or curves: [{fn, color, at}]
K.factorTree(140, { at, box, step: 0.7 });          // computes the prime factors itself
K.flow(["Sunlight", "Electrons move", "DC current", "Inverter → AC"], { at: [t1, t2, t3, t4], box, dir: "row" });
K.timeline([{ year: 1632, label: "Kaam shuru", at: t1 }, { year: "~1653", label: "Poora", at: t2 }], { at, box });
K.arrow(x1, y1, x2, y2, { at, color: "yellow" });  // stage px, drawn on
const s = K.svg(`<circle cx="200" cy="150" r="90" fill="none" stroke="#F2C14E" stroke-width="6"/>`,
                { box, at, enter: "none" });        // your own SVG, viewBox = the box size
K.draw(s, at, 1.2);
```

## Worlds: places, buildings, maps, big scenes (history, geography, science)

A world is an SVG canvas (`w` x `h` world units) seen through a camera. `full: true` fills the whole stage
behind the header and captions (best for history); otherwise it sits in `box`.

```js
const w = K.world({ full: true, w: 1600, h: 1000, at: K.S(0, 0), keep: true });
w.camera([                                         // x, y = world point in the centre; zoom 1 = world fills the view
  { at: K.S(0, 0), x: 800, y: 500, zoom: 1, dur: 0.1 },
  { at: K.S(1, 0), x: 800, y: 300, zoom: 2.2, dur: 1.6 },           // move over dur seconds, then hold
  { at: K.S(2, 0), x: 400, y: 600, zoom: 1.4, dur: 1.4, drift: 0.004 },   // drift: slow push-in while holding
]);
w.pin(800, 260, "Onion dome", { at: K.findWord(1, 0, "dome"), side: "right", len: 110, color: "yellow", sub: "white marble" });
// pins stay readable at any zoom; side: right | left | top | bottom; len in units
K.art.label("Illustrative reconstruction", { at: K.S(0, 0), keep: true });
```
The camera never shows past the world's edge. A second, smaller world (`box`) can show a plan or map inset.

### Art primitives (draw into the latest world, or `{ into: someWorld.g }`)

Each takes `{ x, y, w, h, color, at, enter, dur, ... }` and returns an SVG group; **x is the centre and y the
base (ground line)** for structures; with `at` it is drawn on (`enter: "draw"`) when the narrator names it.
Build a building part by part: plinth → body → dome → minarets, each at its own word.

| Primitive | Notes |
|---|---|
| `sky({top, bottom})`, `sun({x, y, r})`, `cloud({x, y, w})`, `hills({y, h, color, seed})`, `water({x, y, w, h})`, `ground({y, h, color, grass})` | the setting (x, y here = top-left for areas) |
| `tree({x, y, h, style: "round"\|"cypress"})`, `palm`, `person({x, y, h, pose: "stand"\|"walk"\|"point"\|"raise"\|"carry", color})`, `crowd({x, y, w, n, h, seed})` | people are simple silhouettes |
| `block({x, y, w, h, color, iwan, chamfer, arches, tiers, archStyle, windows, rows, door, cornice})` | the body of any building; `iwan` = big central arch (Mughal/Persian), `windows` for houses/forts |
| `dome({x, y, w, h, style: "onion"\|"hemisphere"\|"ribbed", drum, finial})`, `chhatri({x, y, w, h})`, `minaret({x, y, w, h, tiers})`, `tower({x, y, w, h, top: "battlement"\|"cone"\|"flat"})` | y = where it sits |
| `arch({x, y, w, h, style: "round"\|"pointed"\|"horseshoe", frame})`, `column({x, y, w, h, style: "doric"\|"ionic"\|"indian"})`, `gate({x, y, w, h, domes})`, `roof({x, y, w, h, style: "sloped"\|"flat"\|"pagoda"})`, `window({style: "arch"\|"rect"\|"jali"})`, `stairs({steps})`, `brickWall({x, y, w, h})` | |
| `pyramid({x, y, w, h})`, `ziggurat({tiers})`, `stupa`, `templeShikhara`, `garden({view: "front"\|"plan", trees})`, `boat({x, y, w})`, `wheel({x, y, r, spokes})` | |
`K.art.colors` has the shared palette (`marble, sand, stone, brick, wood, roof, green, water, gold, ...`);
`K.art.shade(hex, 0.8)` darkens. Add your own shapes with `K.sv("path", {...})` into `w.g`.

## Recipe: a maths concept (landscape; adapts to portrait)

```js
const sp = K.split();
K.presenter({ at: K.S(0, 0), keep: true, box: sp.presenter, poses: [{ at: K.S(0, 0), pose: "wave" }, { at: K.S(1, 0), pose: "point" }] });
const [top, mid] = K.stack(sp.board, [0.25, 0.75]);
K.heading("Factorisation se solve karo", { at: K.S(0, 0), box: top });
K.formula("pq = 0 \\Rightarrow p = 0 \\text{ ya } q = 0", { at: K.S(0, 1), box: mid, sub: "1 quadratic → 2 linear" });
const b = K.board({ at: K.S(1, 0), box: sp.board });
b.line("2x^2 - 5x + 3 = 0", K.S(1, 0) + 0.3, { note: "a = 2, b = −5, c = 3" });
b.line("ac = 6 \\to -2, -3", K.S(1, 1), { note: "product 6, sum −5" });
const ans = b.line("x = \\frac{3}{2}, 1", K.S(1, 2), { color: "yellow" }); b.box(ans, K.S(1, 2) + 1.2);
K.cards([["ac", "Product ac, sum b"], ["split", "Middle term todo"], ["= 0", "Har factor zero"]],
        { at: [K.S(2, 0), K.S(2, 0) + 1, K.S(2, 0) + 2], box: sp.board });
```

## Recipe: a place in history (portrait or landscape)

```js
const w = K.world({ full: true, w: 1200, h: 1900, at: K.S(0, 0), keep: true }), A = K.art;
A.sky({}); A.sun({ x: 960, y: 260, r: 55 }); A.ground({ y: 1100, h: 800 });
A.block({ x: 600, y: 1112, w: 860, h: 70, arches: 0, at: K.S(0, 0) + 0.4 });                    // plinth
A.block({ x: 600, y: 1042, w: 470, h: 300, iwan: true, chamfer: true, at: K.S(0, 0) + 1.2 });   // body
A.dome({ x: 600, y: 742, w: 300, h: 380, at: K.findWord(1, 0, "dome") });                       // when it is named
A.minaret({ x: 175, y: 1112, w: 56, h: 560, at: K.findWord(2, 1, "minaret") });
A.label("Illustrative reconstruction", { at: K.S(0, 0), keep: true });
w.camera([{ at: K.S(0, 0), x: 600, y: 1000, zoom: 1.3, dur: 0.1 }, { at: K.S(1, 0), x: 600, y: 650, zoom: 2.4, dur: 1.6 }]);
w.pin(600, 430, "Onion dome", { at: K.findWord(1, 0, "dome"), sub: "white marble" });
K.timeline([{ year: "c. 1632", label: "Building starts", at: K.S(3, 0) }, { year: "c. 1653", label: "Complete", at: K.S(3, 1) }],
           { at: K.S(3, 0), box: K.stack(K.layout.main, [0.6, 0.4])[1] });   // dates only when the narration gives them
```

Two complete examples come with this reference (`maths-real-numbers`, `history-taj-mahal`): match their quality.

## Checking your work

Stills at any time: the page honours `index.html#record&t=12.5`. `index.html#check&t=12.5` puts
`{errors, warnings, overflow}` into the page title: `errors` = script errors and kit misuse (e.g. a sentence that
does not exist), `overflow` = elements overlapping each other, reaching into the caption bar or off the stage.
Look at stills at each scene's key moments and fix anything cramped, overlapping or too small to read.
