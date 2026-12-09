"""Sarvam Bulbul text to speech over HTTPS, standard library only.

POST https://api.sarvam.ai/text-to-speech, header api-subscription-key; body text (up to 2,500 characters),
language_code, model (bulbul:v3 | bulbul:v4-flash), speaker, pace (0.5-2), speech_sample_rate,
enable_preprocessing. The answer is {"request_id", "audios": [base64 WAV]}; errors are
{"error": {"message", "code"}} with 400/403/422/429/500 (docs.sarvam.ai, read 2026-12-09).
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://api.sarvam.ai/text-to-speech"
MAX_CHARS = 2500


class SarvamError(RuntimeError):
    pass


def _friendly(status: int, body: str) -> str:
    try:
        err = json.loads(body).get("error", {})
        msg, code = err.get("message", ""), err.get("code", "")
    except ValueError:
        msg, code = body[:300], ""
    if status in (401, 403) or code in ("invalid_api_key_error", "authentication_error"):
        return "Sarvam refused the API key. Check it in Settings."
    if status == 429 or code in ("insufficient_quota_error", "rate_limit_exceeded_error"):
        return f"Sarvam quota or rate limit reached ({msg or code}). Wait a moment or check your plan."
    return f"Sarvam error {status}{' ' + code if code else ''}: {msg}".strip()


def synth(text: str, out: Path, *, key: str, model: str, speaker: str, language: str, pace: float = 1.0,
          retries: int = 2, timeout: float = 90) -> Path:
    if not key:
        raise SarvamError("No Sarvam API key. Add it in Settings (or set SARVAM_API_KEY).")
    if len(text) > MAX_CHARS:
        raise SarvamError(f"A scene is {len(text)} characters; Sarvam takes {MAX_CHARS} at most.")
    body = {
        "text": text, "language_code": language, "model": model, "speaker": speaker,
        "pace": round(min(2.0, max(0.5, pace)), 2), "speech_sample_rate": 24000,
        "enable_preprocessing": True,
    }
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"api-subscription-key": key, "Content-Type": "application/json",
                                          "Accept": "application/json", "User-Agent": "video-studio/1.0"})
    last = ""
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            audios = data.get("audios") or []
            if not audios:
                raise SarvamError("Sarvam answered without audio.")
            out.write_bytes(base64.b64decode("".join(audios[:1])))
            return out
        except urllib.error.HTTPError as e:
            last = _friendly(e.code, e.read().decode("utf-8", "replace"))
            if e.code not in (429, 500, 502, 503, 504) or attempt == retries:
                raise SarvamError(last) from None
        except urllib.error.URLError as e:
            last = f"Could not reach Sarvam ({e.reason}). Check the internet connection."
            if attempt == retries:
                raise SarvamError(last) from None
        time.sleep(1.5 * (attempt + 1))
    raise SarvamError(last)
