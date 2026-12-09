"""Tests for studio/sources.py (Script Writer sources): chatter prefilter, caption parsing, HTML extraction, files.

    .venv-app\\Scripts\\python -m unittest tests.test_sources_writer -v
    set STUDIO_NET_TESTS=1 to also fetch a real YouTube lecture's subtitles and a real notes page.
"""
import json
import os
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import sources  # noqa: E402
from studio.sources import SourceError, prefilter  # noqa: E402

NET = os.environ.get("STUDIO_NET_TESTS") == "1"


def removed_texts(text):
    kept, removed = prefilter(text)
    return kept, [r["text"] for r in removed], {r["text"]: r["reason"] for r in removed}


class PrefilterTests(unittest.TestCase):
    def test_removes_classroom_chatter_roman(self):
        lines = {
            "Hello bacho kya haal chal hai?": "greeting",
            "Namaste students.": "greeting",
            "Kya sab aa gaye hain?": "attendance",
            "Chalo class shuru karte hain.": "housekeeping",
            "Meri awaaz aa rahi hai?": "audio-check",
            "Screen dikh rahi hai?": "audio-check",
            "Chat mein batao.": "housekeeping",
            "Agar video achha lage to like share aur subscribe karna, bell icon dabana mat bhoolna.": "promo",
            "Doubts ho to comment section mein likho.": "housekeeping",
            "Next video mein milte hain, bye bye.": "housekeeping",
            "Ok? Theek hai?": None,  # split into two fillers
            "[Music]": "tag",
        }
        kept, gone, reasons = removed_texts("\n".join(lines))
        for line, reason in lines.items():
            if reason:
                self.assertIn(line, gone, line)
                self.assertEqual(reasons[line], reason, line)
        self.assertIn("Ok?", gone)
        self.assertIn("Theek hai?", gone)
        self.assertEqual(kept.strip(), "")

    def test_removes_devanagari_chatter(self):
        text = ("हेलो हाय नमस्ते आदाब स श्री अकाल की\nहालचाल कैसे हैं आप लोग\n"
                "नमस्ते बच्चों, कैसे हो सब?\nलाइक करो और चैनल को सब्सक्राइब करो\nटाटा बाय बाय")
        kept, gone, _ = removed_texts(text)
        self.assertEqual(kept.strip(), "", kept)
        self.assertEqual(len(gone), 5)

    def test_keeps_content_and_strips_vocative(self):
        text = ("Toh bacho, limit ka matlab hai ki jab x kisi value ke paas jata hai to function kis value ke paas jata hai.\n"
                "Chalo ab example dekhte hain, x square minus 4 by x minus 2.\n"
                "Ok so the derivative of sin x is cos x.\n"
                "तो बच्चों, डेरिवेटिव का मतलब है बदलने की रफ़्तार।\n"
                "Welcome back to the series on calculus where today we derive the product rule step by step.\n"
                "Sab log comment karo ki samajh aaya ya nahi, aur limit ki definition yaad rakhna kyunki exam mein aati hai.")
        kept, gone, _ = removed_texts(text)
        self.assertEqual(gone, [])
        self.assertIn("Limit ka matlab hai", kept)               # "Toh bacho," stripped, content kept
        self.assertNotIn("bacho", kept.split("\n")[0].lower())
        self.assertIn("डेरिवेटिव का मतलब है", kept)
        self.assertNotIn("बच्चों", kept)
        self.assertIn("x square minus 4", kept)
        self.assertIn("product rule", kept)
        self.assertIn("limit ki definition", kept)

    def test_timestamps_and_tags(self):
        kept, gone, reasons = removed_texts("00:12:31 Ab derivative dekhte hain, derivative ek limit hai.\n(applause)\n12:05")
        self.assertIn("Ab derivative dekhte hain, derivative ek limit hai.", kept)
        self.assertNotIn("00:12:31", kept)
        self.assertEqual(reasons.get("(applause)"), "tag")

    def test_paragraphs_survive(self):
        kept, _, _ = removed_texts("Limit ek value hai.\nHello bacho.\n\nDerivative slope hai.")
        self.assertEqual(kept, "Limit ek value hai.\n\nDerivative slope hai.")


class CaptionTests(unittest.TestCase):
    def test_json3_lines_paragraphs_and_tags(self):
        data = {"events": [
            {"tStartMs": 0, "dDurationMs": 1500, "segs": [{"utf8": "limit ka"}, {"utf8": " matlab"}]},
            {"tStartMs": 1500, "dDurationMs": 10, "aAppend": 1, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 1600, "dDurationMs": 1500, "segs": [{"utf8": "[Music]"}]},
            {"tStartMs": 1700, "dDurationMs": 1500, "segs": [{"utf8": "value ke paas jana"}]},
            {"tStartMs": 9000, "dDurationMs": 1500, "segs": [{"utf8": "ab derivative"}]},
        ]}
        text = sources.parse_json3(json.dumps(data))
        self.assertEqual(text, "limit ka matlab\nvalue ke paas jana\n\nab derivative")

    def test_vtt_rolling_duplicates_collapse(self):
        vtt = """WEBVTT
Kind: captions
Language: hi

00:00:00.000 --> 00:00:02.000 align:start position:0%
limit<00:00:00.500><c> ka</c><00:00:01.000><c> matlab</c>

00:00:02.000 --> 00:00:02.010
limit ka matlab

00:00:02.010 --> 00:00:04.000
limit ka matlab
hai value ke paas

00:00:04.000 --> 00:00:06.000
hai value ke paas
[Music]
jana
"""
        text = sources.parse_vtt(vtt)
        self.assertEqual(text.count("limit ka matlab"), 1, text)
        self.assertEqual(text.count("hai value ke paas"), 1, text)
        self.assertIn("jana", text)
        self.assertNotIn("<c>", text)
        self.assertNotIn("Music", text)

    def test_srt(self):
        srt = "1\n00:00:01,000 --> 00:00:02,000\nNamaste\n\n2\n00:00:02,500 --> 00:00:04,000\n<i>Limit</i> ek value hai\n"
        self.assertEqual(sources.parse_vtt(srt), "Namaste Limit ek value hai")

    def test_squash_repeats(self):
        self.assertEqual(sources._squash("the limit is the limit is four"), "the limit is four")


class YoutubeIdTests(unittest.TestCase):
    def test_ids(self):
        for url in ("https://www.youtube.com/watch?v=qRqO5ZxJFHk&t=42s", "https://youtu.be/qRqO5ZxJFHk?t=42",
                    "youtube.com/shorts/qRqO5ZxJFHk", "https://m.youtube.com/watch?v=qRqO5ZxJFHk&list=PLx",
                    "https://www.youtube.com/live/qRqO5ZxJFHk?si=abc"):
            self.assertEqual(sources.youtube_id(url), "qRqO5ZxJFHk", url)
        self.assertTrue(sources.is_youtube("https://youtu.be/abc"))
        self.assertFalse(sources.is_youtube("https://school.careers360.com/x"))

    def test_playlist_refused(self):
        with self.assertRaises(SourceError) as cm:
            sources.youtube_id("https://www.youtube.com/playlist?list=PL123")
        self.assertIn("playlist", str(cm.exception))

    def test_pick_track(self):
        info = {"subtitles": {"live_chat": [{}], "en": [{}]}, "automatic_captions": {"hi-orig": [{}], "hi": [{}]}}
        self.assertEqual(sources._pick_track(info), ("en", "subtitles:en", False))
        info = {"subtitles": {}, "automatic_captions": {"en": [{}], "hi-orig": [{}], "hi": [{}]}}
        self.assertEqual(sources._pick_track(info), ("hi-orig", "auto-subtitles:hi", True))
        info = {"subtitles": {"hi-IN": [{}], "en": [{}]}, "automatic_captions": {}}
        self.assertEqual(sources._pick_track(info)[0], "hi-IN")
        self.assertIsNone(sources._pick_track({"subtitles": {}, "automatic_captions": {}}))


class HtmlTests(unittest.TestCase):
    PAGE = """<html><head><title>Limits Notes</title><style>.x{}</style></head><body>
<header><nav><a href="/">Home</a><a href="/exams">Exams</a></nav></header>
<div class="breadcrumb"><a href="/">Home</a> / <a href="/ncert">NCERT</a></div>
<article><h1>Limits and Derivatives</h1>
<p>A limit tells us the value a function approaches.</p>
<h2>Algebra of limits</h2>
<ul><li>Sum rule: lim [f(x)+g(x)] = lim f(x) + lim g(x)</li><li>Product rule holds too</li></ul>
<p>Formula: <math alttext="\\lim_{x\\to a} \\frac{x^n-a^n}{x-a} = n a^{n-1}"><mi>x</mi></math></p>
<table><tr><th>f(x)</th><th>f'(x)</th></tr><tr><td>sin x</td><td>cos x</td></tr></table>
<div><a href="/a">Related one</a></div><div><a href="/b">Related two</a></div><div><a href="/c">Related three</a></div>
<div><a href="/d">Related four</a></div>
</article><aside>Download App</aside><footer>Copyright</footer><script>var a=1;</script></body></html>"""

    def test_extract(self):
        title, body = sources.extract_html(self.PAGE)
        self.assertEqual(title, "Limits Notes")
        for want in ("Limits and Derivatives", "A limit tells us", "Algebra of limits", "- Sum rule",
                     "\\frac{x^n-a^n}{x-a}", "sin x | cos x"):
            self.assertIn(want, body)
        for junk in ("Home", "Exams", "Download App", "Copyright", "var a", "Related one", "NCERT"):
            self.assertNotIn(junk, body)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_encodings(self):
        s = "लिमिट ka matlab: x → a"
        (self.d / "a.txt").write_bytes(s.encode("utf-8"))
        (self.d / "b.txt").write_bytes(b"\xef\xbb\xbf" + s.encode("utf-8"))
        (self.d / "c.txt").write_bytes(s.encode("utf-16"))
        (self.d / "d.txt").write_bytes("café “limit”".encode("cp1252"))
        for name in "abc":
            r = sources.fetch({"kind": "file", "value": str(self.d / f"{name}.txt")}, self.d)
            self.assertEqual(r["text"], s, name)
            self.assertEqual(r["method"], "file")
            self.assertEqual(r["language"], "hi")
        self.assertEqual(sources.fetch({"kind": "file", "value": str(self.d / "d.txt")}, self.d)["text"], "café “limit”")

    def test_docx(self):
        p = self.d / "notes.docx"
        xml = ('<?xml version="1.0"?><w:document xmlns:w="w"><w:body>'
               '<w:p><w:r><w:t>Limits &amp; Derivatives</w:t></w:r></w:p>'
               '<w:p><w:r><w:t xml:space="preserve">lim x→0 </w:t></w:r><w:r><w:t>sin x / x = 1</w:t></w:r></w:p>'
               '</w:body></w:document>')
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("word/document.xml", xml)
        r = sources.fetch({"kind": "file", "value": str(p)}, self.d)
        self.assertEqual(r["text"], "Limits & Derivatives\nlim x→0 sin x / x = 1")

    def test_pdf_simple_and_fallback(self):
        lines = [f"Line {i}: the derivative of x to the power n is n times x to the power n minus one." for i in range(8)]
        content = "BT /F1 12 Tf 72 720 Td " + " T* ".join(f"({ln}) Tj" for ln in lines) + " ET"
        stream = zlib.compress(content.encode("latin-1"))
        pdf = (b"%PDF-1.4\n1 0 obj << /Length " + str(len(stream)).encode() + b" /Filter /FlateDecode >>\nstream\n"
               + stream + b"\nendstream\nendobj\ntrailer << >>\n%%EOF")
        p = self.d / "simple.pdf"
        p.write_bytes(pdf)
        r = sources.fetch({"kind": "file", "value": str(p)}, self.d)
        self.assertEqual(r["method"], "pdf")
        self.assertIn("Line 7: the derivative of x", r["text"])
        self.assertEqual(r["path"], str(p))
        # unreadable PDF: no text, the path for Claude to read
        bad = self.d / "scan.pdf"
        bad.write_bytes(b"%PDF-1.4\n1 0 obj << /Filter /DCTDecode >>\nstream\n\xff\xd8\xff\nendstream\n%%EOF")
        r = sources.fetch({"kind": "file", "value": str(bad)}, self.d)
        self.assertEqual((r["text"], r["method"], r["path"]), ("", "pdf", str(bad)))

    def test_srt_file_and_errors(self):
        (self.d / "x.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nLimit ek value hai\n", encoding="utf-8")
        self.assertEqual(sources.fetch({"kind": "file", "value": str(self.d / "x.srt")}, self.d)["text"],
                         "Limit ek value hai")
        with self.assertRaises(SourceError):
            sources.fetch({"kind": "file", "value": str(self.d / "missing.txt")}, self.d)
        (self.d / "a.xyz").write_text("x", encoding="utf-8")
        with self.assertRaises(SourceError):
            sources.fetch({"kind": "file", "value": str(self.d / "a.xyz")}, self.d)
        with self.assertRaises(SourceError):
            sources.fetch({"kind": "text", "value": "  "}, self.d)

    def test_pasted(self):
        r = sources.fetch({"kind": "text", "value": "Limit ek value hai."}, self.d)
        self.assertEqual((r["method"], r["chars"], r["language"]), ("pasted", 19, "en"))


@unittest.skipUnless(NET, "set STUDIO_NET_TESTS=1 for network tests")
class NetworkTests(unittest.TestCase):
    def test_youtube_auto_subtitles_hindi(self):
        # Next Toppers, "Limits and Derivatives | CBSE Class 11th Maths" (18 min, Hindi auto-captions)
        logs, procs = [], []
        with tempfile.TemporaryDirectory() as d:
            r = sources.fetch({"kind": "youtube", "value": "https://youtu.be/qRqO5ZxJFHk?t=42"}, Path(d),
                              logs.append, procs.append)
        self.assertEqual(r["method"], "auto-subtitles:hi")
        self.assertGreater(r["chars"], 5000)
        self.assertIn("लिमिट", r["text"])
        self.assertTrue(procs)
        kept, removed = prefilter(r["text"])
        self.assertTrue(any(x["reason"] == "greeting" for x in removed))
        self.assertGreater(len(kept), 0.9 * r["chars"])

    def test_notes_page(self):
        r = sources.fetch({"kind": "url", "value":
                           "https://school.careers360.com/ncert/ncert-class-11th-maths-chapter-13-limits-and-derivatives-notes"},
                          Path(tempfile.gettempdir()))
        self.assertEqual(r["method"], "html")
        text = r["text"].lower()
        for want in ("sandwich", "quotient", "sin x", "left"):
            self.assertIn(want, text)
        for junk in ("login", "sign up", "download app"):
            self.assertNotIn(junk, text)


if __name__ == "__main__":
    unittest.main()
