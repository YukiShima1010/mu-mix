"""スタート画面（起動時に、ぼかした画面の上に浮かぶカード）。

ロゴ・バージョン・説明と、使い方のスライドを表示する。
左下の［ヘルプ］で GitHub を開き、右下の［曲を開く］からそのまま始められる。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from mu_mix import __version__
from mu_mix.gui import theme

HELP_URL = "https://github.com/YukiShima1010/mu-mix#はじめての方へ"
ICON_PATH = Path(__file__).parent / "assets" / "icon.png"

# (番号, 見出し, 説明, 強調する色)
SLIDES: list[tuple[str, str, str, str]] = [
    (
        "1",
        "曲を開く",
        "曲のファイルを、このウィンドウにドラッグ＆ドロップ。\n"
        "または右下の［曲を開く］から選びます（15 分まで）。",
        theme.STEM_COLORS["vocals"],
    ),
    (
        "2",
        "AI がパートに分ける",
        "ボーカル・ドラム・ベースなど 6 つに分けます。\n"
        "「段階」なら、すぐ使えて裏で高品質版に切り替わります。",
        theme.STEM_COLORS["drums"],
    ),
    (
        "3",
        "好きな音量で再生する",
        "フェーダーで音量を上げ下げ。M でミュート、S でソロ。\n"
        "Space で再生、ダブルクリックで 0 dB に戻ります。",
        theme.STEM_COLORS["bass"],
    ),
    (
        "4",
        "ゆっくり・くり返し練習する",
        "速度スライダーで、音程を変えずにゆっくり再生。\n"
        "波形の上をドラッグすると、その区間をくり返します。",
        theme.STEM_COLORS["piano"],
    ),
    (
        "5",
        "書き出す",
        "［書き出し］で今のバランスを WAV / MP3 / FLAC に。\n"
        "設定は曲ごとに保存され、次に開くと元に戻ります。",
        theme.STEM_COLORS["other"],
    ),
]


class _Dots(QWidget):
    """スライドの位置を示す点。"""

    def __init__(self, count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.count = count
        self.index = 0
        self.setFixedSize(count * 18, 12)

    def set_index(self, i: int) -> None:
        self.index = i
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802, ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self.count):
            active = i == self.index
            p.setBrush(
                theme.qcolor(theme.ACCENT if active else theme.SUBTEXT, 255 if active else 90)
            )
            w = 14.0 if active else 8.0
            p.drawRoundedRect(QRectF(i * 18 + (14 - w) / 2, 2, w, 8), 4, 4)
        p.end()


class _StemBars(QWidget):
    """カードの飾り: 6 パートの色の短い線。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(6 * 24, 6)

    def paintEvent(self, event) -> None:  # noqa: N802, ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i, name in enumerate(("vocals", "drums", "bass", "guitar", "piano", "other")):
            p.setBrush(QColor(theme.STEM_COLORS[name]))
            p.drawRoundedRect(QRectF(i * 24, 0, 18, 6), 3, 3)
        p.end()


class _Slide(QWidget):
    def __init__(self, number: str, title: str, text: str, color: str) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        badge = QLabel(number)
        badge.setFixedSize(48, 48)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {color}; color: {theme.BG}; border-radius: 24px;"
            " font-size: 22px; font-weight: 800;"
        )
        body = QVBoxLayout()
        body.setSpacing(6)
        heading = QLabel(title)
        heading.setStyleSheet(f"color: {color}; font-size: 18px; font-weight: 700;")
        desc = QLabel(text)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px; line-height: 150%;")
        body.addWidget(heading)
        body.addWidget(desc)
        body.addStretch()
        lay.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(body, stretch=1)


class StartOverlay(QWidget):
    """メインウィンドウ全体を覆い、中央にカードを浮かべる。背景のウィンドウはぼかす。"""

    openRequested = Signal()
    closed = Signal()

    CARD_WIDTH = 680

    def __init__(self, window: QWidget, blur_target: QWidget) -> None:
        super().__init__(window)
        self.window_ = window
        self.blur_target = blur_target
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card = QFrame()
        self.card.setObjectName("startCard")
        self.card.setFixedWidth(self.CARD_WIDTH)
        self.card.setStyleSheet(
            f"QFrame#startCard {{ background: {theme.PANEL};"
            f" border: 1px solid {theme.BORDER}; border-radius: 18px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(60)
        shadow.setOffset(0, 16)
        shadow.setColor(QColor(0, 0, 0, 200))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card, alignment=Qt.AlignmentFlag.AlignCenter)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(36, 16, 36, 22)
        lay.setSpacing(8)

        # 閉じるボタン
        self.close_btn = QPushButton("✕", self.card)
        self.close_btn.setToolTip("閉じる（Esc）")
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; color: {theme.SUBTEXT};"
            " font-size: 16px; padding: 0; }"
            f"QPushButton:hover {{ color: {theme.TEXT}; }}"
        )

        # ロゴ・名前・バージョン・説明
        logo = QLabel()
        pix = QPixmap(str(ICON_PATH))
        if not pix.isNull():
            dpr = self.devicePixelRatioF() or 1.0
            pix = pix.scaled(
                int(72 * dpr),
                int(72 * dpr),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            pix.setDevicePixelRatio(dpr)
            logo.setPixmap(pix)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name = QLabel("mu-mix")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f"color: {theme.ACCENT}; font-size: 26px; font-weight: 800;")
        self.version_label = QLabel(f"バージョン {__version__}")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setStyleSheet(f"color: {theme.SUBTEXT}; font-size: 12px;")
        catch = QLabel("好きなパートを、好きな音量で")
        catch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        catch.setStyleSheet(f"color: {theme.TEXT}; font-size: 16px; font-weight: 600;")
        about = QLabel(
            "曲を AI でパートごとに分けて、楽器の練習や耳コピに使いやすい音にするアプリです。\n"
            "分離はすべてこのパソコンの中で行い、曲をインターネットに送りません。"
        )
        about.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {theme.SUBTEXT}; font-size: 12px;")
        bars = _StemBars()
        for w in (logo, name, self.version_label):
            lay.addWidget(w)
        lay.addWidget(bars, alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(catch)
        lay.addWidget(about)

        # スライド
        slide_box = QFrame()
        slide_box.setObjectName("slideBox")
        slide_box.setStyleSheet(
            f"QFrame#slideBox {{ background: {theme.BG}; border-radius: 12px; }}"
        )
        sb = QVBoxLayout(slide_box)
        sb.setContentsMargins(22, 16, 22, 10)
        self.slides = QStackedWidget()
        for number, title, text, color in SLIDES:
            self.slides.addWidget(_Slide(number, title, text, color))
        self.slides.setFixedHeight(76)
        sb.addWidget(self.slides)
        nav = QHBoxLayout()
        self.prev_btn = self._nav_button("‹", "前へ")
        self.next_btn = self._nav_button("›", "次へ")
        self.dots = _Dots(len(SLIDES))
        nav.addWidget(self.prev_btn)
        nav.addStretch()
        nav.addWidget(self.dots)
        nav.addStretch()
        nav.addWidget(self.next_btn)
        sb.addLayout(nav)
        lay.addSpacing(4)
        lay.addWidget(slide_box)

        # 下のボタン: 左にヘルプ、右に曲を開く
        bottom = QHBoxLayout()
        self.help_btn = QPushButton("ヘルプ（GitHub）")
        self.help_btn.setToolTip("使い方・困ったときのページを開きます")
        self.open_btn = QPushButton("曲を開く")
        self.open_btn.setDefault(True)
        self.open_btn.setStyleSheet(
            f"QPushButton {{ background: {theme.ACCENT}; color: {theme.BG}; border: none;"
            " font-weight: 700; padding: 8px 22px; }"
            f"QPushButton:hover {{ background: #7fd6fa; }}"
        )
        bottom.addWidget(self.help_btn)
        bottom.addStretch()
        bottom.addWidget(self.open_btn)
        lay.addSpacing(4)
        lay.addLayout(bottom)

        for b in (self.close_btn, self.prev_btn, self.next_btn, self.help_btn, self.open_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.clicked.connect(self.dismiss)
        self.prev_btn.clicked.connect(lambda: self.go(self.slides.currentIndex() - 1))
        self.next_btn.clicked.connect(lambda: self.go(self.slides.currentIndex() + 1))
        self.help_btn.clicked.connect(self.open_help)
        self.open_btn.clicked.connect(self._open)
        self.go(0)

        window.installEventFilter(self)
        self.hide()

    def _nav_button(self, text: str, tip: str) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setFixedSize(34, 28)
        b.setStyleSheet("font-size: 18px; padding: 0;")
        return b

    # ---- スライド ----
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.close_btn.move(self.card.width() - 44, 14)

    def go(self, index: int) -> None:
        index = max(0, min(index, self.slides.count() - 1))
        self.slides.setCurrentIndex(index)
        self.dots.set_index(index)
        self.prev_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(index < self.slides.count() - 1)

    # ---- 表示・非表示 ----
    def popup(self) -> None:
        self.setGeometry(self.window_.rect())
        blur = QGraphicsBlurEffect(self.blur_target)
        blur.setBlurRadius(14)
        self.blur_target.setGraphicsEffect(blur)
        self.go(0)
        self.show()
        self.raise_()
        self.setFocus()

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self.blur_target.setGraphicsEffect(None)
        self.hide()
        self.closed.emit()

    def _open(self) -> None:
        self.dismiss()
        self.openRequested.emit()

    def open_help(self) -> None:
        QDesktopServices.openUrl(QUrl(HELP_URL))

    # ---- 描画・イベント ----
    def paintEvent(self, event) -> None:  # noqa: N802, ARG002
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))
        p.end()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        # カードの外をクリックしたら閉じる
        if not self.card.geometry().contains(e.position().toPoint()):
            self.dismiss()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        key = e.key()
        if key == Qt.Key.Key_Escape:
            self.dismiss()
        elif key == Qt.Key.Key_Right:
            self.go(self.slides.currentIndex() + 1)
        elif key == Qt.Key.Key_Left:
            self.go(self.slides.currentIndex() - 1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._open()
        else:
            super().keyPressEvent(e)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.window_ and event.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(self.window_.rect())
        return False
