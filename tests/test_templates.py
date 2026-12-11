"""AI scenes, templates mode (studio/templates.py + studio/scenes/templates.js): cleaning Claude's plan, scene.js,
and a real page (headless Edge) drawing every template in 16:9 and 9:16 without page or layout errors.

    .venv-app\\Scripts\\python -m unittest tests.test_templates -v
    .venv-app\\Scripts\\python tests\\test_templates.py stills      (only renders the stills, into tests/_work/templates)
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import templates, visuals  # noqa: E402
from studio.render import browser as br  # noqa: E402

WORK = ROOT / "tests" / "_work" / "templates"

# scene texts (Roman, so word references are easy to read in the test)
SCENES = [
    ("Equations of Motion", ["Aaj hum motion ki equations padhenge.", "Ye sab constant acceleration ke liye hain."]),
    ("Car from rest", ["Ek car rest se chalti hai.", "Acceleration teen meter per second square hai.",
                       "Chaar second baad velocity kitni?", "Velocity barah meter per second aati hai."]),
    ("Distance", ["Ab distance nikaalte hain.", "Formula s barabar ut plus half at square.",
                  "Distance chaubees meter aata hai."]),
    ("Third equation", ["Teesri equation time ke bina kaam karti hai.", "v square minus u square barabar do a s."]),
    ("Real numbers", ["Number line par dekho.", "Teen by chaar yahan hai.", "Root two yahan hai."]),
    ("Factor tree", ["Ek sau chalees ko todte hain.", "Do, do, paanch aur saat.", "Ye primes ka product hai."]),
    ("Graph", ["Ab position ka graph dekho.", "Ye parabola hai.", "t barabar do par value dekho."]),
    ("Taj Mahal", ["Ye Taj Mahal hai, Agra mein.", "Iska bada dome safed marble ka hai.",
                   "Chaar minarein chaaron taraf hain."]),
    ("Taj ka base", ["Neeche ek uncha plinth hai.", "Poori building ek saath dekho."]),
    ("History", ["Kaam solah sau battees mein shuru hua.", "Solah sau tirpan mein poora hua."]),
    ("Solar cell", ["Sunlight cell par padti hai.", "Electrons move karte hain.", "DC current banta hai.",
                    "Inverter AC banata hai."]),
    ("Key points", ["Pehla, acceleration constant ho.", "Doosra, motion seedhi line mein ho.",
                    "Teesra, units same rakho."]),
    ("Rational vs irrational", ["p by q rational hai.", "Root two irrational hai.", "Dono milkar real numbers."]),
    ("Distance vs displacement", ["Distance poora path hai.", "Hamesha positive.",
                                  "Displacement shortest path hai.", "Zero bhi ho sakta hai."]),
    ("Yaad rakho", ["Teen equations yaad rakho.", "v barabar u plus a t.", "Aur v square minus u square."]),
]


def fake_timing(width=1920, height=1080, ratio="16:9", scenes=SCENES, title="Motion in a Straight Line"):
    out, t = [], 2.2
    for i, (heading, sents) in enumerate(scenes):
        ss = []
        for text in sents:
            words, w0 = [], t
            for w in text.split():
                dur = 0.18 + 0.05 * len(w)
                words.append({"text": w, "start": round(w0, 3), "end": round(w0 + dur, 3)})
                w0 += dur + 0.06
            ss.append({"text": text, "start": round(t, 3), "end": round(w0, 3), "words": words})
            t = w0 + 0.35
        out.append({"index": i, "heading": heading, "start": ss[0]["start"], "end": ss[-1]["end"], "sentences": ss})
        t += 0.45
    return {"width": width, "height": height, "fps": 30, "duration": round(t + 0.8, 3), "ratio": ratio,
            "title": title, "title_end": 2.2, "header": "Physics", "handle": "@explainyy__", "palette": "night",
            "scenes": out}


def chapter_of(t, first=0, last=None):
    last = len(t["scenes"]) - 1 if last is None else last
    chs = [(first, last + 1)]
    if first > 0:
        chs = [(0, first)] + chs
    return visuals.chapter_info(t, chs, len(chs) - 1)


EVERY = {"items": [
    {"t": "title", "at": [0, 0], "text": "Equations of Motion", "sub": "constant acceleration", "kicker": "Chapter 3"},
    {"t": "board", "at": [1, 0], "title": "Car from rest", "lines": [
        {"x": "u = 0,\\ a = 3\\text{ m/s}^2,\\ t = 4\\text{ s}", "at": [1, 1], "note": "given"},
        {"x": "v = u + at", "at": [1, 2]},
        {"x": "v = 0 + 3 \\times 4 = 12\\text{ m/s}", "at": [1, 3, "barah"], "hl": True}]},
    {"t": "board", "at": [2, 0], "lines": [
        {"x": "s = ut + \\frac{1}{2}at^2", "at": [2, 1], "note": "second equation"},
        {"x": "s = 0 + \\frac{1}{2} \\times 3 \\times 4^2", "at": [2, 1, "half"]},
        {"x": "s = 24\\text{ m}", "at": [2, 2], "hl": True}]},
    {"t": "formula", "at": [3, 0], "title": "Third equation", "tex": "v^2 - u^2 = 2as", "sub": "time nahi chahiye",
     "subAt": [3, 1]},
    {"t": "numberline", "at": [4, 0], "title": "Real numbers", "from": -2, "to": 3, "marks": [
        {"v": 0.75, "label": "3/4", "at": [4, 1]}, {"v": "sqrt(2)", "label": "\\sqrt{2}", "at": [4, 2]},
        {"v": -1.5, "label": "-1.5", "at": [4, 2, "yahan"]}]},
    {"t": "tree", "at": [5, 0], "title": "Prime factorisation", "n": 140, "then": [5, 2]},
    {"t": "plot", "at": [6, 0], "title": "x vs t", "x": [0, 4], "xlabel": "t", "ylabel": "x",
     "curves": [{"fn": "5*t^2 + 2*t + 1", "label": "x = 5t^2 + 2t + 1", "at": [6, 1]}],
     "dots": [{"x": 2, "label": "t = 2", "at": [6, 2]}]},
    {"t": "building", "at": [7, 0], "kind": "mughal_tomb", "name": "Taj Mahal, Agra", "color": "marble",
     "dome": "onion", "minarets": 4,
     "stops": [{"at": [7, 1, "dome"], "focus": "dome"}, {"at": [7, 2], "focus": "minaret"},
               {"at": [8, 0], "focus": "base"}, {"at": [8, 1], "focus": "whole"}],
     "pins": [{"part": "dome", "label": "Onion dome", "sub": "white marble", "at": [7, 1, "dome"]},
              {"part": "minaret", "label": "Minaret", "at": [7, 2]}, {"part": "base", "label": "Plinth", "at": [8, 0]}]},
    {"t": "timeline", "at": [9, 0], "title": "Kab bana", "events": [
        {"year": "1632", "label": "Kaam shuru", "at": [9, 0]}, {"year": "1653", "label": "Poora hua", "at": [9, 1]}]},
    {"t": "flow", "at": [10, 0], "title": "Solar cell", "steps": [
        {"text": "Sunlight", "at": [10, 0]}, {"text": "Electrons move", "at": [10, 1]},
        {"text": "DC current", "at": [10, 2]}, {"text": "Inverter: AC", "at": [10, 3]}]},
    {"t": "points", "at": [11, 0], "title": "Kab use karein", "items": [
        {"text": "Acceleration constant ho", "at": [11, 0]}, {"text": "Motion seedhi line mein", "at": [11, 1]},
        {"text": "Units same rakho (m, s)", "at": [11, 2]}]},
    {"t": "cards", "at": [12, 0], "title": "Numbers", "items": [
        {"head": "\\frac{p}{q}", "text": "Rational", "at": [12, 0]},
        {"head": "\\sqrt{2}", "text": "Irrational", "at": [12, 1]},
        {"head": "R", "text": "Real = dono", "at": [12, 2]}]},
    {"t": "compare", "at": [13, 0], "title": "Distance vs Displacement",
     "left": {"head": "Distance", "items": [{"text": "Poora path", "at": [13, 0]}, {"text": "Hamesha +", "at": [13, 1]}]},
     "right": {"head": "Displacement", "at": [13, 2], "items": [{"text": "Shortest path", "at": [13, 2]},
                                                                  {"text": "0 ya negative bhi", "at": [13, 3]}]}},
    {"t": "summary", "at": [14, 0], "items": [
        {"text": "Teen equations", "at": [14, 0]}, {"text": "$v = u + at$", "at": [14, 1]},
        {"text": "$v^2 - u^2 = 2as$", "at": [14, 2]}]},
]}


def make_page(cdir: Path, t: dict, chapter: dict, plan: dict) -> dict:
    """A chapter folder like visuals.prepare() makes, with scene.js from the (validated) plan."""
    if cdir.exists():
        shutil.rmtree(cdir, ignore_errors=True)
    cdir.mkdir(parents=True)
    for name in ("kit.js", "kit.css", "templates.js"):
        shutil.copyfile(visuals.KIT / name, cdir / name)
    shutil.copyfile(visuals.KIT / "template.html", cdir / "index.html")
    (cdir / "timing.js").write_text("window.TIMING = " + json.dumps(t, ensure_ascii=False) + ";\n", encoding="utf-8")
    (cdir / "chapter.json").write_text(json.dumps(chapter), encoding="utf-8")
    clean, warnings = templates.validate(plan, t, chapter)
    (cdir / "scenes.json").write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
    (cdir / "scene.js").write_text(templates.scene_js(clean, t, chapter), encoding="utf-8")
    return {"plan": clean, "warnings": warnings}


def still_times(t: dict, chapter: dict) -> list[float]:
    """Late in every sentence of the chapter (all of them, not the 12 visuals.check picks by default)."""
    out = []
    for sc in t["scenes"][chapter["first"]:chapter["last"] + 1]:
        for se in sc["sentences"]:
            out.append(round(se["start"] + 0.8 * (se["end"] - se["start"]), 2))
    return out


class Validate(unittest.TestCase):
    def setUp(self):
        self.t = fake_timing()
        self.ch = chapter_of(self.t, 3, 8)

    def test_refs_are_clamped_into_the_chapter(self):
        plan = {"items": [{"t": "formula", "at": [0, 0], "tex": "a = b"},
                          {"t": "points", "at": [99, 7], "items": [{"text": "x", "at": [5, 99]}]}]}
        clean, w = templates.validate(plan, self.t, self.ch)
        for it in clean["items"]:
            self.assertTrue(3 <= it["at"][0] <= 8, it)
            self.assertLess(it["at"][1], len(self.t["scenes"][it["at"][0]]["sentences"]))
        self.assertTrue(any("outside this chapter" in x for x in w), w)

    def test_unknown_templates_and_fields_are_dropped(self):
        plan = {"items": [{"t": "video", "at": [3, 0]}, {"t": "formula", "at": [3, 0], "tex": "E = mc^2",
                                                         "onload": "alert(1)", "html": "<b>x</b>"}]}
        clean, w = templates.validate(plan, self.t, self.ch)
        f = [it for it in clean["items"] if it["t"] == "formula"][0]
        self.assertEqual(set(f), {"t", "at", "tex"})
        self.assertFalse(any(it["t"] == "video" for it in clean["items"]))
        self.assertTrue(any("video" in x for x in w))

    def test_every_scene_gets_a_template(self):
        clean, w = templates.validate({"items": [{"t": "title", "at": [4, 1], "text": "Hi"}]}, self.t, self.ch)
        scenes = sorted({it["at"][0] for it in clean["items"]})
        self.assertEqual(scenes, list(range(3, 9)))
        self.assertEqual(clean["items"][0]["at"], [3, 0], "the chapter starts with a heading card")
        hi = [it for it in clean["items"] if it.get("text") == "Hi"][0]
        self.assertEqual(hi["at"], [4, 0], "a scene's first item starts at its first sentence")

    def test_carried_building_tour_needs_no_card(self):
        plan = {"items": [{"t": "building", "at": [7, 0], "kind": "fort",
                           "stops": [{"at": [8, 1], "focus": "gate"}]}]}
        ch = chapter_of(self.t, 7, 8)
        clean, w = templates.validate(plan, self.t, ch)
        self.assertEqual([it["t"] for it in clean["items"]], ["building"], w)

    def test_bad_content_never_raises(self):
        for plan in (None, [], "text", 5, {"items": "no"}, {"items": [None, 3, "x", {"t": None}]},
                     {"items": [{"t": "plot", "at": "soon", "curves": [{"fn": "import os"}]},
                                {"t": "board", "at": [3, 0], "lines": "x = 1"},
                                {"t": "tree", "at": [4, 0], "n": "many"},
                                {"t": "numberline", "at": [5, 0], "from": 9, "to": 1, "marks": [{"v": "sqrt(", "at": [5, 0]}]},
                                {"t": "building", "at": [6, 0], "kind": "spaceship", "color": "url(x)", "minarets": 99},
                                {"t": "compare", "at": [7, 0], "left": "x"},
                                {"t": "cards", "at": [8, 0], "items": [{"head": "\x0crac{1}{2}", "text": "half"}] * 9}]}):
            clean, w = templates.validate(plan, self.t, self.ch)
            self.assertIsInstance(clean["items"], list)
            self.assertTrue(all(it["t"] in templates.SPEC for it in clean["items"]))
            json.dumps(clean)

    def test_defaults_caps_and_fixes(self):
        plan = {"items": [
            {"t": "plot", "at": [3, 0], "curves": [{"fn": "import os"}, {"fn": "x^2"}]},
            {"t": "building", "at": [4, 0], "kind": "Mughal Tomb", "color": "url(x)", "minarets": 99},
            {"t": "cards", "at": [5, 0], "items": [{"head": "\x0crac{1}{2}", "text": "half", "at": [5, 0]}] * 9},
            {"t": "board", "at": [6, 0], "lines": "x = 1"},
            {"t": "tree", "at": [7, 0], "n": "many"},
            {"t": "numberline", "at": [8, 0], "from": 0, "to": 1, "marks": [{"v": "sqrt(5)", "label": "√5"}]}]}
        clean, w = templates.validate(plan, self.t, self.ch)
        by = {it["t"]: it for it in clean["items"]}
        self.assertEqual([c["fn"] for c in by["plot"]["curves"]], ["x^2"])
        self.assertEqual(by["building"]["kind"], "mughal_tomb")
        self.assertEqual(by["building"]["minarets"], 4)
        self.assertNotIn("color", by["building"])
        self.assertEqual(len(by["cards"]["items"]), 4)
        self.assertEqual(by["cards"]["items"][0]["head"], "\\frac{1}{2}", "a lost backslash is put back")
        self.assertEqual(by["board"]["lines"], [{"x": "x = 1"}])
        self.assertNotIn("tree", by, "a tree without a number is a title card")
        self.assertGreaterEqual(by["numberline"]["to"], 3, "the range grows to show its marks")

    def test_parts_after_the_item_ends_are_dropped(self):
        plan = {"items": [{"t": "points", "at": [3, 0], "items": [{"text": "a", "at": [3, 1]}, {"text": "b", "at": [5, 0]}]},
                          {"t": "formula", "at": [4, 0], "tex": "x"}]}
        clean, w = templates.validate(plan, self.t, self.ch)
        pts = [it for it in clean["items"] if it["t"] == "points"][0]
        self.assertEqual([p["text"] for p in pts["items"]], ["a"])

    def test_two_items_at_the_same_time(self):
        plan = {"items": [{"t": "title", "at": [3, 0], "text": "A"}, {"t": "formula", "at": [3, 0], "tex": "x"}]}
        clean, w = templates.validate(plan, self.t, self.ch)
        s3 = [it for it in clean["items"] if it["at"][0] == 3]
        times = [it["at"] for it in s3]
        self.assertEqual(len(set(map(tuple, times))), len(times), clean)

    def test_tex_the_kit_does_not_know(self):
        self.assertEqual(templates.tex_fix(r"a \Leftarrow b"), "a ⇐ b")
        self.assertEqual(templates.tex_fix(r"\dfrac{1}{2}"), r"\frac{1}{2}")
        self.assertEqual(templates.tex_fix(r"\mathbb{R}"), "ℝ")
        self.assertEqual(templates.tex_fix(r"a \xrightarrow{\int} v"), "a →^{∫} v")
        self.assertEqual(templates.tex_fix(r"\frac{a}{b} \times \sqrt{2}"), r"\frac{a}{b} \times \sqrt{2}", "known: kept")
        clean, _ = templates.validate({"items": [{"t": "cards", "at": [3, 0], "items": [
            {"head": r"\vec{F}", "text": r"m/s^2 and $\mathbf{F}$", "at": [3, 0]}]}]}, self.t, self.ch)
        card = clean["items"][0]["items"][0]
        self.assertEqual(card["text"], "m/s² and ${F}$")

    def test_expressions(self):
        self.assertAlmostEqual(templates.expr_value("5x^2 + 2x + 1", 2), 25)
        self.assertAlmostEqual(templates.expr_value("sqrt(2)"), 2 ** 0.5)
        self.assertAlmostEqual(templates.expr_value("-x^2", 3), -9)
        self.assertAlmostEqual(templates.expr_value("2(x+1)", 1), 4)
        self.assertAlmostEqual(templates.expr_value("sin(pi/2)"), 1)
        for bad in ("import os", "x^", "__import__('os')", "(1", "eval(1)", "", "x;y"):
            self.assertFalse(templates.expr_ok(bad), bad)


class SceneJs(unittest.TestCase):
    def test_deterministic_and_versioned(self):
        t = fake_timing()
        ch = chapter_of(t)
        clean, _ = templates.validate(json.loads(json.dumps(EVERY)), t, ch)
        a = templates.scene_js(clean, t, ch)
        clean2, _ = templates.validate(json.loads(json.dumps(EVERY)), t, ch)
        self.assertEqual(a, templates.scene_js(clean2, t, ch))
        self.assertIn("K.tpl.chapter(", a)
        self.assertEqual(templates.version(), templates.version())
        self.assertRegex(templates.version(), r"^[0-9a-f]{12}$")

    def test_every_template_survives_validation(self):
        t = fake_timing()
        clean, w = templates.validate(json.loads(json.dumps(EVERY)), t, chapter_of(t))
        self.assertEqual({it["t"] for it in clean["items"]}, set(templates.SPEC))
        self.assertEqual(w, [])

    def test_prompt_and_schema(self):
        t = fake_timing()
        ch = chapter_of(t, 3, 8)
        t["outline"] = [f"scene {i}" for i in range(len(t["scenes"]))]
        system, user = templates.prompt(t, ch)
        self.assertIn("S(3,0): Teesri equation", user)
        self.assertNotIn("S(2,0)", user)
        self.assertIn("  > 3: scene 3", user)
        self.assertIn('"t": "board"', system)
        self.assertLess(len(system) + len(user), 16000)
        s = templates.schema()
        self.assertEqual(set(s["properties"]["items"]["items"]["properties"]["t"]["enum"]), set(templates.SPEC))
        self.assertLess(len(json.dumps(s)), 2000)


@unittest.skipUnless(any(Path(p).exists() for p in br.BROWSERS), "no Edge or Chrome installed")
class Page(unittest.TestCase):
    """The real page: every template, drawn in 16:9 and 9:16, no page errors and no layout problems."""

    def render(self, w, h, ratio, folder):
        t = fake_timing(w, h, ratio)
        ch = chapter_of(t)
        cdir = WORK / folder if KEEP else Path(tempfile.mkdtemp(prefix="test-tpl-"))
        made = make_page(cdir, t, ch, json.loads(json.dumps(EVERY)))
        self.assertEqual(made["warnings"], [])
        res = visuals.check(cdir, still_times(t, ch))
        return res

    def assert_clean(self, res):
        self.assertEqual(res["errors"], [])
        self.assertEqual(len(res["stills"]), sum(len(s[1]) for s in SCENES))
        self.assertEqual(res.get("layout") or {}, {}, "K.check found layout problems")

    def test_landscape(self):
        self.assert_clean(self.render(1280, 720, "16:9", "every-16x9"))

    def test_portrait(self):
        self.assert_clean(self.render(720, 1280, "9:16", "every-9x16"))

    def test_square_and_45(self):
        self.assert_clean(self.render(720, 720, "1:1", "every-1x1"))
        self.assert_clean(self.render(720, 900, "4:5", "every-4x5"))

    def test_a_broken_item_degrades_to_a_heading(self):
        t = fake_timing(640, 360)
        ch = chapter_of(t, 0, 2)
        cdir = Path(tempfile.mkdtemp(prefix="test-tpl-bad-"))
        make_page(cdir, t, ch, {"items": []})
        # scene.js written by hand (skipping validate): a tree of 1 throws inside the template
        (cdir / "scene.js").write_text(
            'K.tpl.chapter({"items": [{"t": "title", "at": [0, 0], "text": "A"}, {"t": "tree", "at": [1, 0], "n": 1},'
            ' {"t": "nope", "at": [2, 0]}, {"t": "board", "at": [2, 0], "lines": [{"x": "\\\\frac{1}{2}", "at": [77, 0]}]}]},'
            ' {"first": 0, "last": 2});\n'
            # the failures must be warnings, not page errors (a throw here would be a page error)
            'const w = JSON.stringify(window.__warnings);\n'
            'if (!/tree at scene 1 could not be drawn/.test(w) || !/unknown template .{0,2}nope/.test(w)) throw new Error("warnings: " + w);\n',
            encoding="utf-8")
        res = visuals.check(cdir, [3.0, 9.0, 13.0])
        self.assertEqual(res["errors"], [])


KEEP = False

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "stills":
        KEEP = True
        for (w, h, r, f) in ((1280, 720, "16:9", "every-16x9"), (720, 1280, "9:16", "every-9x16"),
                             (720, 720, "1:1", "every-1x1"), (720, 900, "4:5", "every-4x5")):
            if len(sys.argv) > 2 and sys.argv[2] not in f:
                continue
            t = fake_timing(w, h, r)
            ch = chapter_of(t)
            made = make_page(WORK / f, t, ch, json.loads(json.dumps(EVERY)))
            res = visuals.check(WORK / f, still_times(t, ch))
            print(f, "warnings:", made["warnings"], "errors:", res["errors"], "layout:", json.dumps(res.get("layout"), ensure_ascii=False)[:2000])
            print("  sheet:", res["sheet"])
        sys.exit(0)
    unittest.main()
