"""The voice catalogue: Sarvam Bulbul (cloud) and the local engines.

Sarvam lists from docs.sarvam.ai (text-to-speech/convert, read 2026-12-09): bulbul:v3 speakers and the
bulbul:v4-flash personas for Hinglish (enhi), Hindi (hi) and English (en). Speakers are not shared between
models. Local voices are the ones the speech engine's adapters accept (insta reel/_pipeline/speech_engine).
"""
from __future__ import annotations

from pathlib import Path

SARVAM_LANGUAGES = {
    "hi-IN": "Hindi / Hinglish", "en-IN": "English (India)", "bn-IN": "Bengali", "gu-IN": "Gujarati",
    "kn-IN": "Kannada", "ml-IN": "Malayalam", "mr-IN": "Marathi", "od-IN": "Odia", "pa-IN": "Punjabi",
    "ta-IN": "Tamil", "te-IN": "Telugu",
}

SARVAM_V3 = ["shubh", "aditya", "ritu", "priya", "neha", "rahul", "pooja", "rohan", "simran", "kavya", "amit", "dev",
             "ishita", "shreya", "ratan", "varun", "manan", "sumit", "roopa", "kabir", "aayan", "ashutosh", "advait",
             "anand", "tanya", "tarun", "sunny", "mani", "gokul", "vijay", "shruti", "suhani", "mohit", "kavitha",
             "rehan", "soham", "rupali"]

SARVAM_V4_ENHI = ["ishita_enhi_companion", "ishita_enhi_customer", "ishita_enhi_customer_expressive",
                  "sanchita_enhi_companion", "shalini_enhi_companion", "shalini_enhi_customer", "shubh_enhi_companion",
                  "shubh_enhi_ads", "shubh_enhi_banking", "simran_enhi_companion", "simran_enhi_customer",
                  "simran_enhi_banking_expressive", "sunny_enhi_customer"]

SARVAM_V4_HI = ["aayan_hi_conversational", "amit_hi_conversational", "ashutosh_hi_conversational",
                "kabir_hi_conversational", "kavya_hi_conversational", "manan_hi_conversational",
                "rahul_hi_conversational", "sumit_hi_conversational", "aditya_hi_conversational", "aditya_hi_sales",
                "anand_hi_documentary", "anand_hi_news", "aparna_hi_customer", "aparna_hi_kyc", "ashok_hi_character",
                "ashok_hi_news", "chhavi_hi_kids", "ishita_hi_ads", "ishita_hi_edtech", "ishita_hi_banking",
                "ishita_hi_ads_informal", "ishita_hi_devotional", "ishita_hi_numbers", "ishita_hi_social",
                "kunal_hi_kids", "mahesh_hi_documentary", "mani_hi_devotional", "mani_hi_conversational",
                "mohit_hi_conversational", "nachiket_hi_devotional", "priya_hi_recovery", "ratan_hi_latenight",
                "ratan_hi_customer_expressive", "ratan_hi_documentary", "ratan_hi_devotional", "ratan_hi_recovery",
                "ratan_hi_social", "ratan_hi_sports", "ratan_hi_latenight_warm", "rehan_hi_social",
                "ritu_hi_customer_utility", "ritu_hi_kids", "ritu_hi_conversation", "ritu_hi_customer",
                "ritu_hi_edtech", "ritu_hi_ads_formal", "ritu_hi_banking", "ritu_hi_ads_informal",
                "ritu_hi_insurance", "ritu_hi_edtech_bot", "ritu_hi_medical", "ritu_hi_sales", "ritu_hi_reels",
                "ritu_hi_social", "ritu_hi_customer_warm", "ritu_hi_social_lively", "roopa_hi_companion",
                "roopa_hi_narration", "roopa_hi_recovery", "roopa_hi_market", "roopa_hi_conversational",
                "sanchita_hi_assistant", "sanchita_hi_edtech", "sanchita_hi_banking", "sanchita_hi_feedback",
                "sanchita_hi_ads_formal", "sanchita_hi_ads_informal", "sanchita_hi_interview",
                "sanchita_hi_romantic", "sanchita_hi_market", "sanchita_hi_social", "sanchita_hi_kyc",
                "sarika_hi_conversation", "shalini_hi_companion", "shalini_hi_social", "shreya_hi_conversational",
                "shreya_hi_news", "shruti_hi_edtech", "shubh_hi_customer", "shubh_hi_ecomm",
                "shubh_hi_stories_mixed", "shubh_hi_devotional", "shubh_hi_ads", "shubh_hi_recovery",
                "shubh_hi_stories_dramatic", "simran_hi_assistant", "simran_hi_narration", "simran_hi_automobile",
                "simran_hi_conversation", "simran_hi_news_breaking", "simran_hi_social_energetic",
                "simran_hi_social_excited", "simran_hi_latenight", "simran_hi_news", "simran_hi_recovery",
                "simran_hi_sales", "suchitra_hi_ecomm", "suhani_hi_social", "sunny_hi_ads", "sunny_hi_reels",
                "tarun_hi_conversational", "tarun_hi_sales", "chaitra_hi_customer", "shilpa_hi_narration",
                "tanya_hi_narration", "aarti_hi_customer", "advait_hi_character", "aryaman_hi_ads", "chirag_hi_social",
                "girish_hi_devotional", "mukul_hi_ads", "mukul_hi_suspense", "suman_hi_companion", "vaibhav_hi_social",
                "vandana_hi_ecomm", "vipul_hi_social"]

SARVAM_V4_EN = ["aditi_en_stories", "aparna_en_companion", "aparna_en_edtech", "ashwin_en_sports",
                "ashwin_en_sports_energetic", "chandrika_en_stories", "dev_en_recovery", "dev_en_conversational",
                "deven_en_conversation", "ishita_en_customer", "ishita_en_medical", "ishita_en_numbers",
                "ishita_en_social", "ishita_en_stories", "kalpit_en_edtech", "nachiket_en_ads", "neha_en_customer",
                "neha_en_latenight", "nupur_en_kids", "ojas_en_social", "ritu_en_edtech", "ritu_en_latenight",
                "ritu_en_medical", "ritu_en_reels", "rohan_en_recovery", "roopa_en_conversational",
                "rustom_en_suspense", "sanchita_en_companion", "sanchita_en_insurance", "sanchita_en_recovery",
                "sanchita_en_market", "sanchita_en_social", "shabana_en_edtech", "shalini_en_companion",
                "shalini_en_customer", "shubh_en_narration", "shubh_en_numbers", "shubh_en_ads", "shubh_en_recovery",
                "shubh_en_audiobook", "shubh_en_narration_gentle", "shubh_en_sports", "simran_en_narration",
                "simran_en_automobile", "simran_en_conversation", "simran_en_customer", "simran_en_edtech",
                "simran_en_edtech_bot", "simran_en_sales", "simran_en_recovery", "simran_en_ads",
                "simran_en_therapist", "sunny_en_social", "varun_en_ads", "varun_en_suspense",
                "zarina_en_conversation", "amelia_en_conversational", "sophia_en_conversational",
                "girish_en_documentary", "girish_en_devotional", "payal_en_edtech", "sarang_en_narration"]

KOKORO_HINDI = ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"]
KOKORO_ENGLISH = ["af_heart", "af_bella", "af_nicole", "af_sarah", "af_sky", "am_adam", "am_michael", "am_onyx",
                  "am_puck", "bf_emma", "bf_isabella", "bm_george", "bm_fable", "bm_lewis"]


def _label(persona: str) -> str:
    """ishita_hi_ads_informal -> 'Ishita · ads informal'."""
    parts = persona.split("_")
    if len(parts) < 3:
        return persona.capitalize()
    return f"{parts[0].capitalize()} · {' '.join(parts[2:])}"


def catalogue(speech_engine_dir: str, engine_python: str) -> dict:
    """Engines with their voices, options and whether they can run on this PC."""
    se = Path(speech_engine_dir) if speech_engine_dir else None
    pipeline = se.parent if se else None
    se_ok = bool(se and (se / "venv" / "Scripts" / "python.exe").exists())

    def local(name: str) -> bool:
        return se_ok and (pipeline / name / "venv" / "Scripts" / "python.exe").exists()

    kokoro_voices = [{"id": v, "label": v, "group": "Hindi / Hinglish"} for v in KOKORO_HINDI]
    if engine_python:
        kokoro_voices += [{"id": v, "label": v, "group": "English"} for v in KOKORO_ENGLISH]

    return {
        "sarvam": {
            "name": "Sarvam Bulbul", "kind": "cloud", "color": "violet", "available": True,
            "note": "Cloud API: needs a Sarvam API key and internet. Fast, natural Indian voices.",
            "models": {
                "bulbul:v4-flash": {
                    "default": "simran_enhi_companion",
                    "voices": ([{"id": v, "label": _label(v), "group": "Hinglish (enhi)"} for v in SARVAM_V4_ENHI]
                               + [{"id": v, "label": _label(v), "group": "Hindi (hi)"} for v in SARVAM_V4_HI]
                               + [{"id": v, "label": _label(v), "group": "English (en)"} for v in SARVAM_V4_EN]),
                },
                "bulbul:v3": {
                    "default": "shubh",
                    "voices": [{"id": v, "label": v.capitalize(), "group": "Speakers"} for v in SARVAM_V3],
                },
            },
            "languages": SARVAM_LANGUAGES,
        },
        "kokoro": {
            "name": "Kokoro", "kind": "local", "color": "emerald",
            "available": local("kokoro") or bool(engine_python),
            "note": "Local, CPU. Quick; Hindi voices go through the speech engine (numbers, English words, loudness).",
            "voices": kokoro_voices, "default": "hf_alpha",
        },
        "parler": {
            "name": "Indic Parler-TTS", "kind": "local", "color": "pink", "available": local("parler"),
            "note": "Local, GPU. Most expressive local voice; slower, each scene checked by Whisper (up to 4 takes).",
            "voices": [{"id": v, "label": v, "group": "Speakers"} for v in ("Rohit", "Divya", "Aman", "Rani")],
            "default": "Divya",
        },
        "indictts": {
            "name": "Indic-TTS", "kind": "local", "color": "amber", "available": local("tts"),
            "note": "Local, CPU. AI4Bharat FastPitch en+hi; steady and quick.",
            "voices": [{"id": v, "label": v, "group": "Speakers"} for v in ("hindimale", "hindifemale", "male", "female")],
            "default": "hindifemale",
        },
    }
