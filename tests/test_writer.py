"""Script Writer: the pronunciation check (studio/ttslint.py) and the writer's request/prompt (studio/writer.py)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import ttslint, writer  # noqa: E402

GOOD = """# Limits

## Ek example
जैसे, एक्स स्क्वेयर माइनस फ़ोर, बटा एक्स माइनस टू। जवाब है, फ़ोर।
"""


def codes(text, **kw):
    return {i["code"] for i in ttslint.lint(text, **kw)}


class TtsLintTests(unittest.TestCase):
    def test_clean_devanagari_script_passes(self):
        self.assertEqual([i for i in ttslint.lint(GOOD) if i["level"] == "error"], [])

    def test_digits_symbols_and_latin(self):
        c = codes("## A\nलिमिट x→2 of (x^2-4)/(x-2) = 4 है।", english_words="devanagari")
        self.assertTrue({"digits", "symbols", "latin"} <= c)

    def test_roman_english_allowed_but_not_roman_hindi(self):
        self.assertNotIn("latin", codes("## A\nये limit है, और derivative भी।", english_words="roman"))
        self.assertIn("roman_hindi", codes("## A\nlimit kya hai, samjho.", english_words="roman"))

    def test_english_mode_allows_latin(self):
        self.assertEqual([i for i in ttslint.lint("## A\nThe limit is four.", language="english",
                                                  english_words="roman") if i["level"] == "error"], [])

    def test_nukta_chatter_and_stock_phrases(self):
        c = codes("## A\nदोस्तों, फंक्शन की वैल्यू जीरो है। लाइक और सब्सक्राइब करें।")
        self.assertTrue({"nukta", "chatter", "stock_phrase"} <= c)

    def test_scene_length_per_engine(self):
        long_scene = "## A\n" + "ये एक लंबा वाक्य है, जिसमें कई शब्द हैं। " * 12
        self.assertIn("long_scene", codes(long_scene, engine="parler"))
        self.assertNotIn("long_scene", codes(long_scene, engine="sarvam"))

    def test_long_sentence(self):
        self.assertIn("long_sentence", codes("## A\n" + "शब्द " * 40 + "।"))

    def test_hyphenated_hindi_word_is_fine(self):
        self.assertNotIn("symbols", codes("## A\nहर टर्म का डेरिवेटिव, अलग-अलग लीजिए।"))

    def test_summary(self):
        s = ttslint.summary(GOOD, "sarvam")
        self.assertEqual(s["scenes"], 1)
        self.assertGreater(s["estimated_seconds"], 1)


class WriterRequestTests(unittest.TestCase):
    def test_defaults_and_suggested_script(self):
        r = writer.clean_request({"sources": [{"kind": "youtube", "value": "https://youtu.be/x"}],
                                  "topic": " Limits ", "engine": "parler"})
        self.assertEqual(r["topic"], "Limits")
        self.assertEqual(r["english_words"], "devanagari")  # Parler reads Devanagari best
        r = writer.clean_request({"sources": [], "topic": "x", "engine": "sarvam"})
        self.assertEqual(r["english_words"], "roman")
        r = writer.clean_request({"topic": "x", "language": "english", "english_words": "devanagari"})
        self.assertEqual(r["english_words"], "roman")

    def test_bad_values_are_clamped(self):
        r = writer.clean_request({"sources": [{"kind": "ftp", "value": "x"}, {"kind": "text", "value": "  "}],
                                  "topic": "t", "style": "nope", "duration_s": 99999, "language": "fr"})
        self.assertEqual(r["sources"], [])
        self.assertEqual(r["style"], "educational")
        self.assertEqual(r["duration_s"], 3600.0)
        self.assertEqual(r["language"], "hinglish")

    def test_one_hour_target_is_kept(self):
        r = writer.clean_request({"sources": [{"kind": "text", "value": "abc"}], "topic": "t", "duration_s": 3600})
        self.assertEqual(r["duration_s"], 3600.0)

    def test_prompt_has_rules_sources_and_target(self):
        req = writer.clean_request({"sources": [{"kind": "text", "value": "abc"}], "topic": "Limits",
                                    "engine": "kokoro", "duration_s": 120})
        src = [{"kind": "text", "value": "abc", "title": "Pasted", "method": "pasted"},
               {"kind": "file", "value": "C:/x/ch12.pdf", "title": "ch12.pdf", "method": "pdf", "path": "C:/x/ch12.pdf"}]
        p = writer._prompt(req, src, ["limit ka matlab", ""])
        self.assertIn("Limits", p)
        self.assertIn("limit ka matlab", p)
        self.assertIn("Read this file yourself", p)
        self.assertIn("NO digits", p)
        self.assertIn(str(int(120 * ttslint.CPS["kokoro"])), p)
        self.assertIn("hello bacho", p)


if __name__ == "__main__":
    unittest.main()
