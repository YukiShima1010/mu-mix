"""波形・再生位置・A-B 区間の表示（M-05, M-09, M-12）。

クリックでシーク、ドラッグで A-B 区間を指定、右クリックで区間を消す。
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from mu_mix.gui import theme

PEAK_BUCKETS = 4000
DRAG_THRESHOLD_PX = 4


def compute_peaks(stems: np.ndarray, buckets: int = PEAK_BUCKETS) -> np.ndarray:
    """全パート合計（モノラル）を buckets 区間の [最小, 最大] に間引く。``float32[buckets, 2]``。

    15 分の曲でも大きな一時配列を作らないよう、区間ごとに計算する。
    """
    n = stems.shape[2]
    out = np.zeros((buckets, 2), dtype=np.float32)
    if n == 0:
        return out
    edges = np.linspace(0, n, buckets + 1).astype(np.int64)
    chunk = 64  # 区間をまとめて処理する数
    for i in range(0, buckets, chunk):
        a, b = edges[i], edges[min(i + chunk, buckets)]
        mono = stems[:, :, a:b].sum(axis=0).mean(axis=0)
        for j in range(i, min(i + chunk, buckets)):
            s, e = edges[j] - a, edges[j + 1] - a
            if e > s:
                seg = mono[s:e]
                out[j] = (seg.min(), seg.max())
    peak = float(np.abs(out).max())
    if peak > 0:
        out /= peak
    return out


class WaveformView(QWidget):
    seekRequested = Signal(float)  # 秒
    loopSelected = Signal(float, float)  # A 秒, B 秒
    loopCleared = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.peaks: np.ndarray | None = None
        self.duration = 0.0
        self.position = 0.0
        self.loop: tuple[float, float] | None = None
        self.loop_enabled = False
        self._press_x: float | None = None
        self._drag: tuple[float, float] | None = None
        self.setMinimumHeight(90)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(110)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            "クリック: その位置へ移動 / ドラッグ: A-B ループ区間を指定 / 右クリック: 区間を消す"
        )

    def set_track(self, peaks: np.ndarray | None, duration: float) -> None:
        self.peaks = peaks
        self.duration = duration
        self.position = 0.0
        self.loop = None
        self.update()

    def set_peaks(self, peaks: np.ndarray) -> None:
        """段階モードの差し替え: 位置・区間はそのままで波形だけ替える。"""
        self.peaks = peaks
        self.update()

    def set_position(self, sec: float) -> None:
        self.position = sec
        self.update()

    def set_loop(self, loop: tuple[float, float] | None, enabled: bool) -> None:
        self.loop = loop
        self.loop_enabled = enabled
        self.update()

    # ---- 座標 ----
    def _x_for_sec(self, sec: float) -> float:
        return 0 if self.duration <= 0 else sec / self.duration * self.width()

    def _sec_for_x(self, x: float) -> float:
        return float(np.clip(x / max(self.width(), 1), 0, 1) * self.duration)

    # ---- 描画 ----
    def paintEvent(self, event) -> None:  # noqa: N802, ARG002
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), theme.qcolor(theme.PANEL))
        mid = h / 2
        if self.peaks is None or self.duration <= 0:
            p.setPen(theme.qcolor(theme.SUBTEXT))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "波形（曲を開くと表示されます）")
            p.end()
            return

        # A-B 区間
        loop = self._drag or self.loop
        if loop is not None:
            x0, x1 = self._x_for_sec(loop[0]), self._x_for_sec(loop[1])
            alpha = 70 if (self.loop_enabled or self._drag) else 30
            p.fillRect(QRectF(x0, 0, x1 - x0, h), theme.qcolor(theme.ACCENT, alpha))
            p.setPen(QPen(theme.qcolor(theme.ACCENT, 200), 1))
            p.drawLine(QPointF(x0, 0), QPointF(x0, h))
            p.drawLine(QPointF(x1, 0), QPointF(x1, h))
            p.drawText(QRectF(x0 + 3, 2, 20, 14), "A")
            p.drawText(QRectF(x1 + 3, 2, 20, 14), "B")

        # 波形（1 px ごとに縦線）
        n = len(self.peaks)
        play_x = self._x_for_sec(self.position)
        played = QPen(theme.qcolor(theme.ACCENT, 230), 1)
        unplayed = QPen(theme.qcolor(theme.SUBTEXT, 170), 1)
        idx = np.linspace(0, n, w + 1).astype(int)
        for x in range(w):
            a, b = idx[x], max(idx[x + 1], idx[x] + 1)
            lo = float(self.peaks[a:b, 0].min())
            hi = float(self.peaks[a:b, 1].max())
            p.setPen(played if x < play_x else unplayed)
            p.drawLine(
                QPointF(x + 0.5, mid - hi * (mid - 6)), QPointF(x + 0.5, mid - lo * (mid - 6))
            )

        # 再生位置
        p.setPen(QPen(theme.qcolor(theme.TEXT), 2))
        p.drawLine(QPointF(play_x, 0), QPointF(play_x, h))
        p.end()

    # ---- 操作 ----
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if self.duration <= 0:
            return
        if e.button() == Qt.MouseButton.RightButton:
            self.loopCleared.emit()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_x = e.position().x()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._press_x is None:
            return
        x = e.position().x()
        if abs(x - self._press_x) >= DRAG_THRESHOLD_PX:
            a, b = sorted((self._sec_for_x(self._press_x), self._sec_for_x(x)))
            self._drag = (a, b)
            self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._press_x is None:
            return
        if self._drag is not None:
            self.loopSelected.emit(*self._drag)
        else:
            self.seekRequested.emit(self._sec_for_x(e.position().x()))
        self._press_x = None
        self._drag = None
        self.update()
