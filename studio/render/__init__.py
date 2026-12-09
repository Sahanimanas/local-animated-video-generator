"""Frame rendering with Qt (QPainter on a QImage), encoded by FFmpeg. `python -m studio.render plan.json`."""

RATIOS = {
    "9:16": (9, 16),
    "16:9": (16, 9),
    "1:1": (1, 1),
    "4:5": (4, 5),
}


def size_for(ratio: str, quality: int) -> tuple[int, int]:
    """The short side is `quality` (720 or 1080); both sides even, as H.264 needs."""
    a, b = RATIOS.get(ratio, (9, 16))
    if a <= b:
        w, h = quality, quality * b / a
    else:
        w, h = quality * a / b, quality
    return int(round(w / 2)) * 2, int(round(h / 2)) * 2
