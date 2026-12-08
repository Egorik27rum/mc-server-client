"""Build the Inno Setup images using the client icon and workspace colors."""

from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter

root = Path(__file__).resolve().parents[1]
app = QGuiApplication(sys.argv[:1])
icon = QIcon(str(root / "mc_client/assets/app.ico"))
for name, width, height, size, background in (
    ("sidebar", 164, 314, 64, "#142139"),
    ("header", 55, 55, 32, "#0e1524"),
):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(background))
    painter = QPainter(image)
    icon.paint(painter, (width - size) // 2, (height - size) // 2, size, size, Qt.AlignmentFlag.AlignCenter)
    painter.end()
    if not image.save(str(root / "dist" / f"setup-{name}.bmp")):
        raise SystemExit("Failed to save Setup image")
