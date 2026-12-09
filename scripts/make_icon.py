"""Draw Video Studio's icon (studio/assets/icon.ico and icon.png): a violet-to-pink rounded square with a
play triangle and two caption bars. Run with the app Python:  .venv-app\\Scripts\\python scripts\\make_icon.py"""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPolygonF

OUT = Path(__file__).resolve().parent.parent / "studio" / "assets"


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#6366F1"))
    g.setColorAt(0.55, QColor("#8B5CF6"))
    g.setColorAt(1, QColor("#EC4899"))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 56 * s, 56 * s)
    p.setBrush(QColor("#FFFFFF"))
    p.drawPolygon(QPolygonF([QPointF(98 * s, 60 * s), QPointF(98 * s, 146 * s), QPointF(170 * s, 103 * s)]))
    p.setBrush(QColor("#FACC15"))
    p.drawRoundedRect(QRectF(56 * s, 172 * s, 92 * s, 22 * s), 11 * s, 11 * s)
    p.setBrush(QColor(255, 255, 255, 210))
    p.drawRoundedRect(QRectF(156 * s, 172 * s, 44 * s, 22 * s), 11 * s, 11 * s)
    p.end()
    return img


def main() -> int:
    app = QGuiApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    draw(256).save(str(OUT / "icon.png"))
    # .ico: Qt's ICO writer stores one image per save, so write the sizes and pack them ourselves
    import io
    import struct

    from PySide6.QtCore import QBuffer, QIODevice

    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs = []
    for n in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        draw(n).save(buf, "PNG")
        blobs.append(bytes(buf.data()))
    head = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", io.BytesIO()
    for n, blob in zip(sizes, blobs):
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(blob), offset + data.tell())
        data.write(blob)
    (OUT / "icon.ico").write_bytes(head + entries + data.getvalue())
    del app
    print("wrote", OUT / "icon.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
