"""From scene audio to the render plan: where every scene, sentence and word sits on the video's clock.

The narration is the clock: a title card (if any) of TITLE_S seconds, then each scene's audio followed by
SCENE_GAP_S of silence, and TAIL_S at the end. Standard library only.
"""
from __future__ import annotations

from . import audio as au

TITLE_S = 2.2
LEAD_S = 0.3
SCENE_GAP_S = 0.45
TAIL_S = 0.8


def build(scenes: list[dict], durations: list[float], gaps_per_scene: list[list[tuple[float, float, float]]],
          title: str) -> dict:
    """scenes: [{"text", "heading", "sentences"}]; durations[i]: scene i's audio seconds; gaps: its pauses.
    Returns {"title_end", "duration", "scenes": [...]} with absolute times (seconds)."""
    t = TITLE_S if title else LEAD_S
    title_end = t if title else 0.0
    out = []
    for k, (sc, dur, gaps) in enumerate(zip(scenes, durations, gaps_per_scene)):
        starts = au.sentence_starts(sc["sentences"], dur, gaps)
        sentences = []
        for i, text in enumerate(sc["sentences"]):
            s0 = starts[i]
            s1 = starts[i + 1] if i + 1 < len(starts) else dur
            words = text.split()
            sentences.append({
                "text": text, "start": round(t + s0, 3), "end": round(t + s1, 3),
                "words": [{"text": w, "start": round(t + a, 3), "end": round(t + b, 3)}
                          for w, (a, b) in zip(words, au.word_times(words, s0, s1))],
            })
        out.append({"index": k, "heading": sc.get("heading", ""), "start": round(t, 3), "end": round(t + dur, 3),
                    "audio_offset": round(t, 3), "sentences": sentences})
        t += dur + SCENE_GAP_S
    duration = t - SCENE_GAP_S + TAIL_S if scenes else t + TAIL_S
    return {"title_end": title_end, "duration": round(duration, 3), "scenes": out}


def assemble(scene_wavs: list, title: bool, out_path) -> float:
    """Write the full narration track (title silence, scenes, gaps, tail); returns its length in seconds."""
    import array

    track = array.array("h")
    track.extend(au.silence(TITLE_S if title else LEAD_S))
    for i, path in enumerate(scene_wavs):
        track.extend(au.read(path))
        if i + 1 < len(scene_wavs):
            track.extend(au.silence(SCENE_GAP_S))
    track.extend(au.silence(TAIL_S))
    au.write(out_path, track)
    return len(track) / au.RATE
