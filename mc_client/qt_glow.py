"""Decorative workspace lighting drawn above the Qt widgets."""

from PySide6.QtCore import QEasingCurve, QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget


TOP = (105, 145, 201)
BOTTOM = (102, 163, 166)
HALF_CYCLE_MS = 12_000


def set_stops(gradient, color, stops):
    for position, alpha in stops:
        gradient.setColorAt(position, QColor(*color, round(alpha * 255)))


class WorkspaceGlow(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clock = QElapsedTimer()
        self.easing = QEasingCurve(QEasingCurve.Type.BezierSpline)
        self.easing.addCubicBezierSegment(QPointF(.42, 0), QPointF(.58, 1), QPointF(1, 1))
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.update_contours)

    def showEvent(self, event):
        super().showEvent(event)
        self.clock.start()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def corner_size(self):
        return round(min(self.width() * .23, 300)), round(min(self.height() * .2, 156))

    def update_contours(self):
        span, depth = self.corner_size()
        upper = QRegion(self.width() - span - 3, 0, span + 3, depth + 3)
        lower = QRegion(0, self.height() - depth - 3, span + 3, depth + 3)
        self.update(upper.united(lower))

    def contour_opacity(self, elapsed, offset):
        local = elapsed % (2 * HALF_CYCLE_MS) - offset
        pulse = max(0, 1 - abs(2 * local / HALF_CYCLE_MS - 1))
        return .24 + .67 * self.easing.valueForProgress(pulse)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        span, depth = self.corner_size()
        self.draw_halo(painter, width / 2, 2, width * .35, 74, TOP, .13)
        self.draw_halo(painter, width, 0, span, depth, TOP, .22)
        self.draw_halo(painter, 0, height, span, depth, BOTTOM, .22)

        elapsed = self.clock.elapsed() if self.clock.isValid() else 0
        painter.setOpacity(self.contour_opacity(elapsed, 0))
        self.draw_corner(painter, width, 0, -1, 1, span, depth, TOP)
        painter.setOpacity(self.contour_opacity(elapsed, HALF_CYCLE_MS))
        self.draw_corner(painter, 0, height, 1, -1, span, depth, BOTTOM)

    @staticmethod
    def draw_halo(painter, x, y, rx, ry, color, alpha):
        painter.save()
        painter.translate(x, y)
        painter.scale(rx, ry)
        gradient = QRadialGradient(0, 0, 1)
        set_stops(gradient, color, [(0, alpha), (.45, alpha * .51), (.78, alpha * .14), (1, 0)])
        painter.fillRect(QRectF(-1, -1, 2, 2), gradient)
        painter.restore()

    @staticmethod
    def draw_corner(painter, x, y, sx, sy, span, depth, color):
        painter.save()
        painter.translate(x, y)
        painter.scale(sx, sy)
        painter.setPen(Qt.PenStyle.NoPen)
        # Overlapping translucent bands feather the contour without blurring the controls.
        for spread, strength in [(2, .14), (1, .30), (0, .66)]:
            horizontal = QLinearGradient(13, 0, span, 0)
            set_stops(horizontal, color, [(0, .52 * strength), (.5, .20 * strength), (1, 0)])
            painter.setBrush(horizontal)
            painter.drawRoundedRect(QRectF(13 - spread, 2 - spread, span - 13 + 2 * spread,
                                           7 + 2 * spread), 4 + spread, 4 + spread)
            vertical = QLinearGradient(0, 13, 0, depth)
            set_stops(vertical, color, [(0, .46 * strength), (.55, .18 * strength), (1, 0)])
            painter.setBrush(vertical)
            painter.drawRoundedRect(QRectF(2 - spread, 13 - spread, 7 + 2 * spread,
                                           depth - 13 + 2 * spread), 4 + spread, 4 + spread)
        painter.restore()
