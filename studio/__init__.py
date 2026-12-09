"""Video Studio: a plain script in, a narrated, animated video out, in the aspect ratio you choose.

The voice comes from Sarvam (Bulbul, over the internet) or a local model (Kokoro, Indic Parler-TTS,
AI4Bharat Indic-TTS); the picture is drawn frame by frame with Qt and encoded by FFmpeg.

    studio/script.py    plain text -> title, scenes, sentences, words
    studio/voices.py    the voice catalogue per engine
    studio/tts/         Sarvam (stdlib HTTP) and the local engines (each in its own Python)
    studio/audio.py     WAV helpers and sentence/word timing from the narration
    studio/eta.py       time estimates before and during a job, learnt from past jobs
    studio/jobs.py      the job queue: voice -> timing -> render -> finish
    studio/render/      the frame renderer (a separate process) and the visual styles
    studio/server.py    the local HTTP API and the web UI in studio/web/
    studio/__main__.py  the desktop window (QtWebEngine) or --browser
"""

APP_NAME = "Video Studio"
