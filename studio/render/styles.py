"""The three looks a plain script can be drawn in, painted frame by frame with QPainter.

    kinetic  big bold words that pop in as they are spoken, the current word on a coloured pill, over a slowly
             drifting colour background (reel style)
    slides   a slide per scene: its heading, then each sentence as a numbered card that slides in when the
             narrator reaches it, the current one outlined
    minimal  one sentence at a time, centred, karaoke-lit word by word on a calm gradient

All sizes are in "units" of min(width, height) / 1080, so every aspect ratio gets the same proportions.
Qt shapes Devanagari (HarfBuzz) and falls back to Nirmala UI for it, so Hindi and Hinglish captions render
correctly in any of the fonts.
"""
from __future__ import annotations

import bisect
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient)

from .palettes import DEFAULT, PALETTES


def qc(hexstr: str, alpha: float = 1.0) -> QColor:
    """'#RRGGBB' or '#RRGGBBAA' (CSS order; Qt's own 8-digit form is #AARRGGBB)."""
    h = hexstr.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    a = int(h[6:8], 16) if len(h) == 8 else 255
    return QColor(r, g, b, max(0, min(255, int(a * alpha))))


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_out_back(x: float) -> float:
    x = clamp(x)
    c1, c3 = 1.4, 2.4
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


class Base:
    PORTRAIT_LINES = 3
    LANDSCAPE_LINES = 2

    def __init__(self, plan: dict):
        self.plan = plan
        self.W, self.H = plan["width"], plan["height"]
        self.u = min(self.W, self.H) / 1080
        self.portrait = self.H > self.W * 1.1
        self.landscape = self.W > self.H * 1.1
        self.pal = PALETTES.get(plan.get("palette") or DEFAULT, PALETTES[DEFAULT])
        self.family = plan.get("font") or "Segoe UI"
        self.duration = plan["duration"]
        self.title = plan.get("title", "")
        self.title_end = plan.get("title_end", 0.0) if self.title else 0.0
        self.handle = plan.get("handle", "")
        self.scenes = plan["scenes"]
        self.sentences = [(sc, se) for sc in self.scenes for se in sc["sentences"]]
        self.sentence_starts = [se["start"] for _, se in self.sentences]
        self._static_bg: QImage | None = None

    # ------------------------------------------------------------------ helpers
    def font(self, px: float, weight=QFont.Bold) -> QFont:
        f = QFont(self.family)
        f.setPixelSize(max(8, int(round(px))))
        f.setWeight(weight)
        f.setHintingPreference(QFont.PreferNoHinting)
        return f

    def wrap(self, words: list[dict], fm: QFontMetricsF, max_w: float, gap: float = 0.0) -> list[list[dict]]:
        space = fm.horizontalAdvance(" ") + gap
        lines, cur, w = [], [], 0.0
        for word in words:
            ww = fm.horizontalAdvance(word["text"])
            add = ww if not cur else space + ww
            if cur and w + add > max_w:
                lines.append(cur)
                cur, w = [], 0.0
                add = ww
            cur.append({**word, "w": ww})
            w += add
        if cur:
            lines.append(cur)
        return lines

    def current_sentence(self, t: float):
        i = bisect.bisect_right(self.sentence_starts, t) - 1
        return self.sentences[i] if i >= 0 else (None, None)

    def scene_at(self, t: float):
        cur = None
        for sc in self.scenes:
            if sc["start"] - 0.25 <= t:
                cur = sc
        return cur

    def static_background(self, blobs: int = 2) -> QImage:
        if self._static_bg is None:
            img = QImage(self.W, self.H, QImage.Format_ARGB32_Premultiplied)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            g = QLinearGradient(0, 0, self.W, self.H)
            g.setColorAt(0, qc(self.pal["bg"]))
            g.setColorAt(1, qc(self.pal["bg2"]))
            p.fillRect(0, 0, self.W, self.H, QBrush(g))
            spots = [(0.95, 0.05, 0.75), (0.0, 0.95, 0.65), (0.1, 0.1, 0.4)][:blobs]
            for k, (x, y, r) in enumerate(spots):
                rg = QRadialGradient(QPointF(self.W * x, self.H * y), max(self.W, self.H) * r)
                rg.setColorAt(0, qc(self.pal["blobs"][k % 3], 0.38 if self.pal["dark"] else 0.55))
                rg.setColorAt(1, qc(self.pal["blobs"][k % 3], 0.0))
                p.fillRect(0, 0, self.W, self.H, QBrush(rg))
            p.end()
            self._static_bg = img
        return self._static_bg

    def drifting_background(self, p: QPainter, t: float) -> None:
        p.fillRect(0, 0, self.W, self.H, qc(self.pal["bg"]))
        big = max(self.W, self.H)
        for k, col in enumerate(self.pal["blobs"]):
            cx = self.W * (0.5 + 0.42 * math.sin(t * 0.21 + k * 2.1))
            cy = self.H * (0.5 + 0.36 * math.cos(t * 0.17 + k * 1.7))
            rg = QRadialGradient(QPointF(cx, cy), big * 0.62)
            rg.setColorAt(0, qc(col, 0.62 if self.pal["dark"] else 0.7))
            rg.setColorAt(1, qc(col, 0.0))
            p.fillRect(0, 0, self.W, self.H, QBrush(rg))
        if self.pal["dark"]:  # a soft vignette keeps the words readable over the brightest blob
            v = QRadialGradient(QPointF(self.W / 2, self.H / 2), big * 0.75)
            v.setColorAt(0, QColor(0, 0, 0, 0))
            v.setColorAt(1, QColor(0, 0, 0, 120))
            p.fillRect(0, 0, self.W, self.H, QBrush(v))

    def progress_bar(self, p: QPainter, t: float, top: bool) -> None:
        h = 8 * self.u
        y = 22 * self.u if top else self.H - 22 * self.u - h
        x0, w = 40 * self.u, self.W - 80 * self.u
        p.setPen(Qt.NoPen)
        p.setBrush(qc(self.pal["text"], 0.16))
        p.drawRoundedRect(QRectF(x0, y, w, h), h / 2, h / 2)
        g = QLinearGradient(x0, 0, x0 + w, 0)
        g.setColorAt(0, qc(self.pal["badges"][0]))
        g.setColorAt(0.5, qc(self.pal["badges"][1]))
        g.setColorAt(1, qc(self.pal["accent"]))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(x0, y, max(h, w * clamp(t / max(self.duration, 0.1))), h), h / 2, h / 2)

    def draw_handle(self, p: QPainter, bottom_gap: float) -> None:
        if not self.handle:
            return
        f = self.font(30 * self.u, QFont.DemiBold)
        p.setFont(f)
        p.setPen(qc(self.pal["text"], 0.72))
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(self.handle)
        p.drawText(QPointF((self.W - w) / 2, self.H - bottom_gap), self.handle)

    def shadow_text(self, p: QPainter, x: float, baseline: float, text: str, color: QColor, shadow: float) -> None:
        if self.pal["dark"] and shadow > 0:
            p.setPen(QColor(0, 0, 0, int(110 * shadow)))
            p.drawText(QPointF(x, baseline + 4 * self.u), text)
        p.setPen(color)
        p.drawText(QPointF(x, baseline), text)

    def title_card(self, p: QPainter, t: float) -> None:
        a = ease_out_cubic(t / 0.5) * clamp((self.title_end - t) / 0.35)
        if a <= 0:
            return
        f = self.font(104 * self.u if not self.landscape else 96 * self.u, QFont.Black)
        fm = QFontMetricsF(f)
        lines = self.wrap([{"text": w} for w in self.title.split()], fm, self.W * 0.84)
        lh = fm.height() * 1.08
        y0 = (self.H - lh * len(lines)) / 2 - 20 * self.u + (1 - ease_out_cubic(t / 0.5)) * 30 * self.u
        p.setFont(f)
        space = fm.horizontalAdvance(" ")
        for i, line in enumerate(lines):
            lw = sum(w["w"] for w in line) + space * (len(line) - 1)
            x = (self.W - lw) / 2
            for w in line:
                self.shadow_text(p, x, y0 + i * lh + fm.ascent(), w["text"], qc(self.pal["text"], a), a)
                x += w["w"] + space
        bar_w = self.W * 0.22 * ease_out_cubic((t - 0.25) / 0.6)
        if bar_w > 1:
            h = 12 * self.u
            g = QLinearGradient((self.W - bar_w) / 2, 0, (self.W + bar_w) / 2, 0)
            g.setColorAt(0, qc(self.pal["badges"][0], a))
            g.setColorAt(1, qc(self.pal["accent"], a))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(QRectF((self.W - bar_w) / 2, y0 + lh * len(lines) + 24 * self.u, bar_w, h), h / 2, h / 2)

    def paint(self, p: QPainter, t: float) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class Kinetic(Base):
    def __init__(self, plan: dict):
        super().__init__(plan)
        self.size = (92 if self.portrait else 84) * self.u
        self.f = self.font(self.size, QFont.Black)
        self.fm = QFontMetricsF(self.f)
        self.lh = self.fm.height() * 1.14
        self.gap = 0.2 * self.size  # room for the pill round the current word
        max_lines = self.PORTRAIT_LINES if not self.landscape else self.LANDSCAPE_LINES
        max_w = self.W * (0.84 if not self.landscape else 0.78)
        self.pages = []
        for sc in self.scenes:
            for se in sc["sentences"]:
                words = list(se["words"])
                while words:  # greedy pages: as many words as fit in max_lines lines
                    n = len(words)
                    while n > 1 and len(self.wrap(words[:n], self.fm, max_w, self.gap)) > max_lines:
                        n -= 1
                    if n < len(words) and n > 3:  # avoid a lonely word or two on the next page: balance
                        rest = len(words) - n
                        if rest < 3:
                            n = max(3, (len(words) + 1) // 2)
                    chunk = words[:n]
                    words = words[n:]
                    self.pages.append({"start": chunk[0]["start"] - 0.06, "lines": self.wrap(chunk, self.fm, max_w, self.gap),
                                       "heading": sc.get("heading", "")})
        for i, pg in enumerate(self.pages):
            pg["end"] = self.pages[i + 1]["start"] if i + 1 < len(self.pages) else self.duration + 1
        self.page_starts = [pg["start"] for pg in self.pages]

    def paint(self, p: QPainter, t: float) -> None:
        self.drifting_background(p, t)
        if self.title and t < self.title_end:
            self.title_card(p, t)
        else:
            i = bisect.bisect_right(self.page_starts, t) - 1
            if i >= 0:
                self.draw_page(p, self.pages[i], t)
            sc = self.scene_at(t)
            if sc and sc.get("heading"):
                self.heading_chip(p, sc, t)
        self.progress_bar(p, t, top=True)
        self.draw_handle(p, 70 * self.u)

    def heading_chip(self, p: QPainter, sc: dict, t: float) -> None:
        a = ease_out_cubic((t - sc["start"] + 0.25) / 0.4)
        f = self.font(36 * self.u, QFont.Bold)
        fm = QFontMetricsF(f)
        text = sc["heading"]
        w = min(fm.horizontalAdvance(text), self.W * 0.8)
        padx, pady = 30 * self.u, 14 * self.u
        y = self.H * (0.16 if self.portrait else 0.1)
        rect = QRectF((self.W - w) / 2 - padx, y, w + 2 * padx, fm.height() + 2 * pady)
        p.setPen(QPen(qc(self.pal["text"], 0.35 * a), 2 * self.u))
        p.setBrush(qc(self.pal["text"], 0.12 * a))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setFont(f)
        p.setPen(qc(self.pal["text"], a))
        p.drawText(rect, Qt.AlignCenter, fm.elidedText(text, Qt.ElideRight, w))

    def draw_page(self, p: QPainter, pg: dict, t: float) -> None:
        out = clamp((pg["end"] - t) / 0.12)  # quick fade at the hand-over
        lines = pg["lines"]
        space = self.fm.horizontalAdvance(" ") + self.gap
        block = self.lh * len(lines)
        y0 = self.H * (0.54 if self.portrait else 0.5) - block / 2 - (1 - out) * 16 * self.u
        p.setFont(self.f)
        for li, line in enumerate(lines):
            lw = sum(w["w"] for w in line) + space * (len(line) - 1)
            x = (self.W - lw) / 2
            top = y0 + li * self.lh
            for w in line:
                k = (t - (w["start"] - 0.05)) / 0.18
                if k > 0:
                    s = 0.72 + 0.28 * ease_out_back(k)
                    a = clamp(k * 1.6) * out
                    active = w["start"] <= t < w["end"] + 0.04
                    cx, cy = x + w["w"] / 2, top + self.lh / 2
                    p.save()
                    p.translate(cx, cy)
                    p.scale(s, s)
                    if active:
                        padx, pady = 0.14 * self.size, 0.04 * self.size
                        r = QRectF(-w["w"] / 2 - padx, -self.fm.height() / 2 - pady + 2 * self.u,
                                   w["w"] + 2 * padx, self.fm.height() + 2 * pady)
                        p.setPen(Qt.NoPen)
                        p.setBrush(qc(self.pal["accent"], a))
                        p.drawRoundedRect(r, 0.24 * self.size, 0.24 * self.size)
                        p.setPen(qc(self.pal["accent_text"], a))
                        p.drawText(QPointF(-w["w"] / 2, -self.fm.height() / 2 + self.fm.ascent()), w["text"])
                    else:
                        self.shadow_text(p, -w["w"] / 2, -self.fm.height() / 2 + self.fm.ascent(), w["text"],
                                         qc(self.pal["text"], a), a)
                    p.restore()
                x += w["w"] + space


class Slides(Base):
    def __init__(self, plan: dict):
        super().__init__(plan)
        u = self.u
        self.m = (64 if not self.landscape else 90) * u
        self.head_f = self.font((80 if self.portrait else 66) * u, QFont.Black)
        self.card_f = self.font((50 if self.portrait else 44) * u, QFont.DemiBold)
        self.badge_f = self.font(30 * u, QFont.Black)
        self.hfm, self.cfm = QFontMetricsF(self.head_f), QFontMetricsF(self.card_f)
        self.pad, self.badge, self.gap = 32 * u, 64 * u, 24 * u
        self.head_top = self.m + (self.H * 0.06 if self.portrait else 10 * u)
        self.card_w = self.W - 2 * self.m
        text_w = self.card_w - 2 * self.pad - self.badge - 24 * u
        # each scene's heading block, then its cards in pages that fit the space left
        for k, sc in enumerate(self.scenes):
            heading = sc.get("heading") or self.title or f"Part {k + 1}"
            sc["_head_lines"] = self.wrap([{"text": w} for w in heading.split()], self.hfm, self.card_w)[:2]
            top = self.head_top + 60 * u + len(sc["_head_lines"]) * self.hfm.height() * 1.05 + 40 * u
            bottom = self.H - self.m - 50 * u
            pages, cur, y = [], [], top
            for n, se in enumerate(sc["sentences"]):
                lines = self.wrap([{"text": w["text"]} for w in se["words"]], self.cfm, text_w)
                h = max(self.badge, len(lines) * self.cfm.height() * 1.12) + 2 * self.pad
                if cur and y + h > bottom:
                    pages.append(cur)
                    cur, y = [], top
                cur.append({"se": se, "n": n, "lines": lines, "y": y, "h": h})
                y += h + self.gap
            if cur:
                pages.append(cur)
            for pg in pages:  # centre each page of cards in the space under the heading
                used = pg[-1]["y"] + pg[-1]["h"] - top
                shift = max(0.0, (bottom - top - used) / 2) * (0.7 if self.portrait else 0.35)
                for card in pg:
                    card["y"] += shift
            sc["_pages"] = pages

    def paint(self, p: QPainter, t: float) -> None:
        p.drawImage(0, 0, self.static_background(2))
        if self.title and t < self.title_end:
            self.title_card(p, t)
        else:
            sc = self.scene_at(t)
            if sc:
                self.draw_scene(p, sc, t)
        self.progress_bar(p, t, top=False)
        self.draw_handle(p, 48 * self.u)

    def draw_scene(self, p: QPainter, sc: dict, t: float) -> None:
        u = self.u
        a = ease_out_cubic((t - sc["start"] + 0.25) / 0.4)
        idx = self.scenes.index(sc)
        # counter chip
        chip_f = self.font(26 * u, QFont.Bold)
        cfm = QFontMetricsF(chip_f)
        label = f"{idx + 1} / {len(self.scenes)}"
        cw = cfm.horizontalAdvance(label) + 36 * u
        rect = QRectF(self.m, self.head_top, cw, cfm.height() + 16 * u)
        p.setPen(Qt.NoPen)
        p.setBrush(qc(self.pal["badges"][idx % len(self.pal["badges"])], a))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setFont(chip_f)
        p.setPen(QColor(255, 255, 255, int(255 * a)))
        p.drawText(rect, Qt.AlignCenter, label)
        # heading
        p.setFont(self.head_f)
        y = self.head_top + 60 * u + (1 - a) * 20 * u
        sp = self.hfm.horizontalAdvance(" ")
        for line in sc["_head_lines"]:
            x = self.m
            for w in line:
                self.shadow_text(p, x, y + self.hfm.ascent(), w["text"], qc(self.pal["text"], a), 0.6 * a)
                x += w["w"] + sp
            y += self.hfm.height() * 1.05
        bar = QRectF(self.m, y + 8 * u, self.W * 0.16 * a, 10 * u)
        g = QLinearGradient(bar.left(), 0, bar.right(), 0)
        g.setColorAt(0, qc(self.pal["badges"][idx % len(self.pal["badges"])]))
        g.setColorAt(1, qc(self.pal["accent"]))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(bar, 5 * u, 5 * u)
        # the page of cards that holds the latest sentence started
        pages = sc["_pages"]
        page = pages[0]
        for pg in pages:
            if pg[0]["se"]["start"] - 0.1 <= t:
                page = pg
        _, current = self.current_sentence(t)
        for card in page:
            self.draw_card(p, card, t, card["se"] is current)

    def draw_card(self, p: QPainter, card: dict, t: float, active: bool) -> None:
        u = self.u
        k = (t - (card["se"]["start"] - 0.1)) / 0.35
        if k <= 0:
            return
        e = ease_out_cubic(k)
        dim = 1.0 if active or t < card["se"]["start"] else 0.62
        a = e * dim
        rect = QRectF(self.m, card["y"] + (1 - e) * 36 * u, self.card_w, card["h"])
        p.setPen(QPen(qc(self.pal["accent"], e), 4 * u) if active else QPen(qc(self.pal["card_border"]), 2 * u))
        p.setBrush(qc(self.pal["card"], e))
        p.drawRoundedRect(rect, 26 * u, 26 * u)
        color = self.pal["badges"][card["n"] % len(self.pal["badges"])]
        b = QRectF(rect.left() + self.pad, rect.top() + self.pad, self.badge, self.badge)
        p.setPen(Qt.NoPen)
        p.setBrush(qc(color, a))
        p.drawEllipse(b)
        p.setFont(self.badge_f)
        p.setPen(QColor(255, 255, 255, int(255 * a)))
        p.drawText(b, Qt.AlignCenter, str(card["n"] + 1))
        p.setFont(self.card_f)
        x0 = b.right() + 24 * u
        lh = self.cfm.height() * 1.12
        text_h = len(card["lines"]) * lh
        y = rect.top() + (rect.height() - text_h) / 2
        sp = self.cfm.horizontalAdvance(" ")
        for line in card["lines"]:
            x = x0
            for w in line:
                p.setPen(qc(self.pal["text"], a))
                p.drawText(QPointF(x, y + (lh - self.cfm.height()) / 2 + self.cfm.ascent()), w["text"])
                x += w["w"] + sp
            y += lh


class Minimal(Base):
    def __init__(self, plan: dict):
        super().__init__(plan)
        self.f = self.font((66 if not self.landscape else 62) * self.u, QFont.Bold)
        self.fm = QFontMetricsF(self.f)
        self.lh = self.fm.height() * 1.18
        for _, se in self.sentences:
            se["_lines"] = self.wrap(se["words"], self.fm, self.W * (0.84 if not self.landscape else 0.74))

    def paint(self, p: QPainter, t: float) -> None:
        p.drawImage(0, 0, self.static_background(1))
        if self.title and t < self.title_end:
            self.title_card(p, t)
        else:
            sc, se = self.current_sentence(t)
            if se is not None:
                self.draw_sentence(p, se, t)
            if sc and sc.get("heading"):
                f = self.font(32 * self.u, QFont.Bold)
                p.setFont(f)
                fm = QFontMetricsF(f)
                text = sc["heading"].upper()
                p.setPen(qc(self.pal["muted"], ease_out_cubic((t - sc["start"] + 0.25) / 0.4)))
                p.drawText(QPointF((self.W - fm.horizontalAdvance(text)) / 2, self.H * (0.14 if self.portrait else 0.12)),
                           text)
        self.progress_bar(p, t, top=False)
        self.draw_handle(p, 52 * self.u)

    def draw_sentence(self, p: QPainter, se: dict, t: float) -> None:
        a0 = ease_out_cubic((t - se["start"] + 0.05) / 0.25)
        lines = se["_lines"]
        sp = self.fm.horizontalAdvance(" ")
        y0 = (self.H - self.lh * len(lines)) / 2 + (1 - a0) * 18 * self.u
        p.setFont(self.f)
        for li, line in enumerate(lines):
            lw = sum(w["w"] for w in line) + sp * (len(line) - 1)
            x = (self.W - lw) / 2
            base = y0 + li * self.lh + (self.lh - self.fm.height()) / 2 + self.fm.ascent()
            for w in line:
                if w["start"] <= t < w["end"] + 0.04:
                    col = qc(self.pal["accent"] if self.pal["dark"] else self.pal["accent"], a0)
                elif t >= w["end"]:
                    col = qc(self.pal["text"], a0)
                else:
                    col = qc(self.pal["text"], 0.38 * a0)
                self.shadow_text(p, x, base, w["text"], col, 0.5 * a0)
                x += w["w"] + sp


STYLES = {"kinetic": Kinetic, "slides": Slides, "minimal": Minimal}
