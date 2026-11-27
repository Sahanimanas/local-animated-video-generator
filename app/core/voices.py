"""Kokoro-82M voices (hexgrad/Kokoro-82M, VOICES.md). A voice id's first letter is its language, which
is also the KPipeline lang_code the engine uses (tts_kokoro.py: KPipeline(lang_code=voice[0]))."""
from __future__ import annotations

DEFAULT_VOICE = "af_heart"
DEFAULT_SPEED = 0.95  # engine/tts_kokoro.py SPEED: a teacher, not a newsreader

LANGUAGES = {
    "a": "English (American)",
    "b": "English (British)",
    "h": "Hindi",
    "e": "Spanish",
    "f": "French",
    "i": "Italian",
    "p": "Portuguese (Brazilian)",
}

VOICES = {
    "a": ["af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova", "af_river",
          "af_sarah", "af_sky", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx",
          "am_puck", "am_santa"],
    "b": ["bf_alice", "bf_emma", "bf_isabella", "bf_lily", "bm_daniel", "bm_fable", "bm_george", "bm_lewis"],
    "h": ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"],
    "e": ["ef_dora", "em_alex", "em_santa"],
    "f": ["ff_siwis"],
    "i": ["if_sara", "im_nicola"],
    "p": ["pf_dora", "pm_alex", "pm_santa"],
}

ALL_VOICES = [v for vs in VOICES.values() for v in vs]

# Caption fonts the engine is designed around (look.py): Segoe UI for Latin script (English, Hinglish
# written in Roman letters), Nirmala UI for Devanagari, which it also covers alongside Latin.
FONTS = ("Segoe UI", "Nirmala UI")

# script "language" values; the engine only records it, the app uses it to suggest a font
SCRIPT_LANGUAGES = ("english", "hinglish", "hindi", "spanish", "french", "italian", "portuguese")


def language_of(voice: str) -> str:
    return LANGUAGES.get(voice[:1], "Unknown")


def describe(voice: str) -> str:
    """af_heart -> 'heart, female'."""
    if len(voice) < 4 or voice[2] != "_":
        return voice
    gender = {"f": "female", "m": "male"}.get(voice[1], "")
    return f"{voice[3:]}, {gender}" if gender else voice[3:]


def suggested_font(language: str, voice: str = "") -> str:
    if language == "hindi" or (language == "" and voice[:1] == "h"):
        return "Nirmala UI"
    return "Segoe UI"


def has_devanagari(text: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in text)
