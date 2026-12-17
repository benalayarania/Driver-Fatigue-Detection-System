"""Custom widgets: video view, value gauges and the EAR timeline."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme


def card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame(objectName="card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(8)
    return frame, layout


class VideoView(QWidget):
    """Shows the picture, a banner for the current level, or a message when there is no picture."""

    def __init__(self) -> None:
        super().__init__()
        self._image: QImage | None = None
        self._banner: tuple[str, str] | None = None
        self.message = "Choose a source and press Start."
        self._tag = ""
        self.setMinimumSize(480, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Video")

    def show_frame(self, image: QImage, banner: tuple[str, str] | None, tag: str) -> None:
        self._image, self._banner, self._tag = image, banner, tag
        self.update()

    def show_message(self, text: str) -> None:
        self._image, self._banner, self.message = None, None, text
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(area, 12, 12)
        p.setClipPath(clip)
        p.fillRect(area, QColor(theme.PANEL))
        if self._image is None:
            p.setPen(QColor(theme.MUTED))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            p.drawText(area.adjusted(48, 48, -48, -48), flags, self.message)
            return
        size = self._image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        left, top = (self.width() - size.width()) / 2, (self.height() - size.height()) / 2
        p.drawImage(QRectF(left, top, size.width(), size.height()), self._image)
        if self._tag:
            self._pill(p, self._tag)
        if self._banner:
            text, color = self._banner
            bar = QRectF(0, self.height() - 60, self.width(), 60)
            p.fillRect(bar, QColor(color))
            font = QFont(self.font())
            font.setPixelSize(19)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(QColor("#12161b"))
            p.drawText(bar, Qt.AlignmentFlag.AlignCenter, text)

    def _pill(self, p: QPainter, text: str) -> None:
        box = QRectF(14, 14, p.fontMetrics().horizontalAdvance(text) + 24, 28)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 19, 24, 215))
        p.drawRoundedRect(box, 14, 14)
        p.setPen(QColor(theme.TEXT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Gauge(QWidget):
    """A labelled value with a bar and a mark at the alert threshold."""

    def __init__(self, label: str, maximum: float, text: str = "{:.2f}", tip: str = "") -> None:
        super().__init__()
        self._max, self._format, self._label = maximum, text, label
        self._bar = _Bar()
        self._value = QLabel("–")
        row = QHBoxLayout()
        row.addWidget(QLabel(label, objectName="muted"))
        row.addStretch()
        row.addWidget(self._value)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        layout.addLayout(row)
        layout.addWidget(self._bar)
        self.setToolTip(tip)

    def set_value(self, value: float | None, threshold: float, active: bool = False) -> None:
        text = "–" if value is None else self._format.format(value)
        text = "0°" if text in ("+0°", "-0°") else text
        self._value.setText(text)
        self.setAccessibleName(f"{self._label}: {text}")
        fill = 0 if value is None else min(abs(value) / self._max, 1)
        self._bar.set(fill, min(threshold / self._max, 1), active)


class _Bar(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(10)
        self._fill, self._mark, self._active = 0.0, 0.0, False

    def set(self, fill: float, mark: float, active: bool) -> None:
        self._fill, self._mark, self._active = fill, mark, active
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.RAISED))
        p.drawRoundedRect(QRectF(0, 2, self.width(), 6), 3, 3)
        if self._fill > 0.01:
            p.setBrush(QColor("#f2994a" if self._active else theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 2, max(self.width() * self._fill, 6), 6), 3, 3)
        if self._mark > 0:
            p.setBrush(QColor(theme.TEXT))
            p.drawRect(QRectF(self.width() * self._mark - 1, 0, 2, 10))


class Timeline(QWidget):
    """Eye opening (EAR) over the last 30 seconds, with the "closed" threshold."""

    SPAN_S, TOP = 30.0, 0.45

    def __init__(self) -> None:
        super().__init__()
        self._data: deque[tuple[float, float | None]] = deque()
        self._threshold = 0.0
        self.setFixedHeight(130)
        self.setAccessibleName("Eye opening over the last 30 seconds")

    def add(self, t: float, ear: float | None, threshold: float) -> None:
        self._data.append((t, ear))
        self._threshold = threshold
        while t - self._data[0][0] > self.SPAN_S:
            self._data.popleft()
        self.update()

    @property
    def last_time(self) -> float:
        return self._data[-1][0] if self._data else -1.0

    def clear(self) -> None:
        self._data.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = QRectF(34, 8, self.width() - 40, self.height() - 34)
        font = QFont(self.font())
        font.setPixelSize(12)
        p.setFont(font)

        def y(v: float) -> float:
            return plot.bottom() - min(v / self.TOP, 1) * plot.height()

        for tick in (0.0, 0.2, 0.4):
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.drawLine(QPointF(plot.left(), y(tick)), QPointF(plot.right(), y(tick)))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y(tick) - 8, 28, 16), Qt.AlignmentFlag.AlignRight, f"{tick:.1f}")
        below = QRectF(plot.left(), plot.bottom() + 6, plot.width(), 18)
        p.drawText(below, Qt.AlignmentFlag.AlignLeft, "30 s ago")
        p.drawText(below, Qt.AlignmentFlag.AlignRight, "now")
        if not self._data:
            return
        now = self._data[-1][0]
        path, pen_down = QPainterPath(), False
        for t, ear in self._data:
            if ear is None:
                pen_down = False
                continue
            point = QPointF(plot.right() - (now - t) / self.SPAN_S * plot.width(), y(ear))
            if pen_down:
                path.lineTo(point)
            else:
                path.moveTo(point)
            pen_down = True
        solid, cap, join = Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
        p.setPen(QPen(QColor(theme.ACCENT), 2, solid, cap, join))
        p.drawPath(path)
        dashed = QPen(QColor(theme.MUTED), 1.5)
        dashed.setDashPattern([4, 3])
        p.setPen(dashed)
        limit = y(self._threshold)
        p.drawLine(QPointF(plot.left(), limit), QPointF(plot.right(), limit))
        p.setPen(QColor(theme.TEXT))
        text = f"closed below {self._threshold:.2f}"
        label = QRectF(plot.left() + 6, limit + 5, p.fontMetrics().horizontalAdvance(text) + 8, 18)
        p.fillRect(label, QColor(theme.PANEL))  # keeps the text readable over the data
        p.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
