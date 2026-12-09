"""A plain script, as typed: no JSON, no visual instructions.

    # How solar panels work          <- optional title (a title card opens the video)

    ## Sunlight                       <- optional heading for the scene that follows (used by the Slides style)
    Sunlight is made of tiny packets of energy called photons. They hit the panel...

    A blank line starts a new scene.

Each scene is voiced in one pass (so the intonation runs across its sentences) and split into sentences
(. ? ! and the Devanagari danda) and words for the captions. Standard library only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_SCENE_CHARS = 2400  # Sarvam takes 2,500 characters a request; longer scenes are split at a sentence

# split on the space after an end mark, keeping a closing quote or bracket with its sentence
_SENTENCE_END = re.compile(r"(?<=[.!?।॥])\s+|(?<=[.!?।॥][\"'”’)\]])\s+")


@dataclass
class Scene:
    text: str
    heading: str = ""
    sentences: list[str] = field(default_factory=list)

    @property
    def chars(self) -> int:
        return len(self.text)


@dataclass
class Script:
    title: str
    scenes: list[Scene]

    @property
    def chars(self) -> int:
        return sum(s.chars for s in self.scenes)

    @property
    def words(self) -> int:
        return sum(len(s.text.split()) for s in self.scenes)

    def to_dict(self) -> dict:
        return {"title": self.title,
                "scenes": [{"text": s.text, "heading": s.heading, "sentences": s.sentences} for s in self.scenes]}


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    return [p.strip() for p in _SENTENCE_END.split(text) if p.strip()]


def _chunk(sentences: list[str], limit: int) -> list[list[str]]:
    """Group sentences so each group's text stays under `limit` characters (a very long sentence is cut at commas
    or spaces)."""
    out, cur, n = [], [], 0
    for s in sentences:
        pieces = [s]
        while len(pieces[-1]) > limit:
            long = pieces.pop()
            cut = max(long.rfind(", ", 0, limit), long.rfind(" ", 0, limit))
            cut = cut if cut > 0 else limit
            pieces += [long[:cut + 1].strip(), long[cut + 1:].strip()]
        for piece in pieces:
            if cur and n + len(piece) + 1 > limit:
                out.append(cur)
                cur, n = [], 0
            cur.append(piece)
            n += len(piece) + 1
    if cur:
        out.append(cur)
    return out


def parse(raw: str) -> Script:
    title, heading, scenes, para = "", "", [], []

    def flush():
        nonlocal heading, para
        text = " ".join(para).strip()
        if text:
            for group in _chunk(split_sentences(text), MAX_SCENE_CHARS):
                scenes.append(Scene(" ".join(group), heading, group))
                heading = ""  # only the first part of a split scene carries the heading
        para = []

    for line in raw.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped.startswith("## "):
            flush()
            heading = stripped[3:].strip()
        elif stripped.startswith("# ") and not title and not scenes and not para:
            title = stripped[2:].strip()
        elif not stripped:
            flush()
        else:
            para.append(stripped)
    flush()
    return Script(title, scenes)


def words_of(sentence: str) -> list[str]:
    return sentence.split()


def slug(text: str, limit: int = 40) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower(), flags=re.UNICODE)
    s = re.sub(r"[\s_-]+", "-", s).strip("-")
    ascii_only = re.sub(r"[^a-z0-9-]", "", s)
    return (ascii_only or "video")[:limit].strip("-") or "video"
