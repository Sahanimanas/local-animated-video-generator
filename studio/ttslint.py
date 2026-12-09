"""Pronunciation check for a plain script: what will make a text-to-speech voice stumble, per voice engine.

The rules come from what worked on this PC (the reel pipeline's Parler/Kokoro/Indic-TTS runs and the Sarvam
videos): Indian voices read Devanagari Hinglish best when English words are also written in Devanagari the way
they are said, numbers and maths are written as words, and commas mark the breaths. Standard library only.

    lint(script, language="hinglish", english_words="devanagari", engine="sarvam") -> list of issues
    Issue: {"level": "error"|"warn"|"info", "code", "msg", "scene", "sentence", "excerpt"}
"""
from __future__ import annotations

import re

from . import script as sp

DIGITS = re.compile(r"[0-9०-९]")
SYMBOLS = re.compile(r"[=+×÷*/^√<>≤≥→←∞π∑∫%&@#|_{}\[\]()]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z']*")
ROMAN_HINDI = re.compile(r"\b(?:hai|hain|kya|nahi|nahin|aur|yeh|ye|woh|bahut|matlab|karte|karo|kaise|kyun|"
                         r"hota|hoti|hote|jaata|jaati|sabse|lekin|isliye|chalo|dekho|samjho|bacho|bachon)\b", re.I)
BANNED = ["दोस्तों", "इस वीडियो में हम", "आइए जानते हैं", "क्या आप जानते हैं कि", "Welcome to", "हेलो दोस्तों"]
CHATTER = re.compile(r"(?:हेलो|हैलो|नमस्ते)\s*(?:बच्चों|बच्चो|स्टूडेंट्स)|क्या हाल चाल|सब आ गए|आवाज़ आ रही|"
                     r"लाइक(?:,| और)?\s*(?:शेयर|सब्सक्राइब)|सब्सक्राइब|बेल आइकन|कमेंट (?:करो|करके|करें)|"
                     r"\b(?:like|share|subscribe)\b|\bhello\s+(?:bacho|bachon|students)\b", re.I)
# common English loanwords that need a nukta for the f/z sound (spelling without one is read with ph/j)
NUKTA = {"फंक्शन": "फ़ंक्शन", "जीरो": "ज़ीरो", "फार्मूला": "फ़ॉर्मूला", "फॉर्मूला": "फ़ॉर्मूला", "फैक्टर": "फ़ैक्टर",
         "फिजिक्स": "फ़िज़िक्स", "फोन": "फ़ोन", "लेफ्ट": "लेफ़्ट", "फाइव": "फ़ाइव", "फोर": "फ़ोर", "फर्स्ट": "फ़र्स्ट",
         "फैक्टराइज": "फ़ैक्टराइज़", "डिफरेंस": "डिफ़रेंस", "डिफरेंशिएशन": "डिफ़रेंशिएशन", "फिगर": "फ़िगर",
         "जूम": "ज़ूम", "साइज": "साइज़", "फोर्स": "फ़ोर्स", "फ्रैक्शन": "फ़्रैक्शन", "फील्ड": "फ़ील्ड", "फॉर्म": "फ़ॉर्म",
         "रिजल्ट": "रिज़ल्ट", "फाइनल": "फ़ाइनल", "फैक्ट": "फ़ैक्ट", "इक्वेशन": "इक्वेशन"}

CPS = {"sarvam": 14.0, "kokoro": 15.0, "parler": 12.0, "indictts": 13.0}
SCENE_LIMIT = {"sarvam": 2400, "kokoro": 900, "parler": 350, "indictts": 700}

ENGINE_NOTES = {
    "sarvam": "Sarvam Hinglish (enhi) voices read code-mixed text: Hindi in Devanagari, English terms in Devanagari "
              "or Roman. Up to 2,500 characters a scene. Digits are normalised, but maths reads best in words.",
    "kokoro": "Kokoro Hindi voices (hf_*, hm_*): everything in Devanagari, English words written as they are said. "
              "English voices (af_*, bm_* ...): English text.",
    "parler": "Indic Parler-TTS: everything in Devanagari; keep scenes short (under ~350 characters), because long "
              "lines can lose their last words.",
    "indictts": "AI4Bharat Indic-TTS: everything in Devanagari; numbers and symbols must be words.",
}


def suggested_english_words(engine: str, language: str) -> str:
    if language == "english":
        return "roman"
    return "roman" if engine == "sarvam" else "devanagari"


def _issue(level, code, msg, scene=None, sentence=None, excerpt=""):
    return {"level": level, "code": code, "msg": msg, "scene": scene, "sentence": sentence, "excerpt": excerpt[:80]}


def lint(text: str, language: str = "hinglish", english_words: str = "devanagari", engine: str = "sarvam") -> list[dict]:
    s = sp.parse(text)
    out: list[dict] = []
    if not s.scenes:
        return [_issue("error", "empty", "The script has no spoken text yet.")]
    indic = language in ("hinglish", "hindi")
    limit = SCENE_LIMIT.get(engine, 900)
    for i, sc in enumerate(s.scenes):
        n = i + 1
        if sc.chars > limit:
            lvl = "error" if engine == "sarvam" and sc.chars > 2400 else "warn"
            out.append(_issue(lvl, "long_scene", f"Scene {n} has {sc.chars} characters; for {engine} keep scenes under "
                              f"{limit}. Split it with a blank line.", n, None, sc.text))
        if not sc.heading and len(s.scenes) > 1:
            out.append(_issue("info", "no_heading", f"Scene {n} has no ## heading (it titles the slide on screen).", n))
        for j, se in enumerate(sc.sentences):
            m = j + 1
            if DIGITS.search(se) and indic:
                out.append(_issue("error", "digits", "Write numbers as words, as they are said (e.g. टू, थ्री, "
                                  "सन् अठारह सौ सत्तावन); a voice guesses how to read digits.", n, m, se))
            sym = sorted(set(SYMBOLS.findall(se)))
            if sym:
                out.append(_issue("error", "symbols", f"Spell out {' '.join(sym)} (e.g. बराबर, प्लस, बटा, की पावर, "
                                  "टेंड्स टू); brackets and symbols are not read naturally.", n, m, se))
            latin = LATIN_WORD.findall(se)
            if indic and english_words == "devanagari" and latin:
                out.append(_issue("error", "latin", f"Write {', '.join(sorted(set(latin))[:6])} in Devanagari as it is "
                                  "said (e.g. limit → लिमिट, NCERT → एन सी ई आर टी).", n, m, se))
            elif indic and english_words == "roman":
                caps = [w for w in latin if len(w) >= 2 and w.isupper()]
                if caps:
                    out.append(_issue("warn", "abbreviation", f"{', '.join(sorted(set(caps)))}: spell abbreviations "
                                      "the way they are said, or the voice may read them as a word.", n, m, se))
            if indic and ROMAN_HINDI.search(se):
                out.append(_issue("error", "roman_hindi", "Hindi words in Roman letters: write Hindi in Devanagari.",
                                  n, m, se))
            words = len(se.split())
            if len(se) > 160 or words > 30:
                out.append(_issue("warn", "long_sentence", f"Long sentence ({words} words): split it, or add a comma "
                                  "where a speaker would breathe.", n, m, se))
            elif len(se) > 110 and "," not in se and "،" not in se:
                out.append(_issue("info", "no_pause", "A long sentence with no comma: add one where the speaker "
                                  "breathes.", n, m, se))
            for bad, good in NUKTA.items():
                if bad in se and good not in se:
                    out.append(_issue("warn", "nukta", f"{bad} → {good} (the nukta makes the f/z sound).", n, m, se))
            if re.search(r"\.\.\.|…|—|–|\"|“|”", se):
                out.append(_issue("info", "punctuation", "Ellipses, dashes and quotes give odd pauses; use a comma "
                                  "or a full stop.", n, m, se))
            for b in BANNED:
                if b in se:
                    out.append(_issue("warn", "stock_phrase", f"“{b}” sounds like a stock YouTube opener.", n, m, se))
            if CHATTER.search(se):
                out.append(_issue("warn", "chatter", "This looks like classroom or channel talk (greeting, like/"
                                  "subscribe); remove it from the narration.", n, m, se))
    return out


def summary(text: str, engine: str = "sarvam") -> dict:
    s = sp.parse(text)
    cps = CPS.get(engine, 14.0)
    return {"chars": s.chars, "scenes": len(s.scenes), "estimated_seconds": round(s.chars / cps + 0.45 * len(s.scenes), 1)}
