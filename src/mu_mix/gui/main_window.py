"""メイン画面（M3, M4）。部品・Player・ワーカーをつなぐ。"""

from __future__ import annotations

import copy
import logging
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from mu_mix import prefs
from mu_mix.audio.export import FORMATS
from mu_mix.audio.io import MAX_DURATION_SEC, SUPPORTED_EXTENSIONS, AudioLoadError, probe
from mu_mix.audio.mixer import MixerState
from mu_mix.audio.player import Player, PlayerError
from mu_mix.gui import theme
from mu_mix.gui.cache_dialog import CacheDialog
from mu_mix.gui.channel_strip import ChannelStrip
from mu_mix.gui.elided_label import ElidedLabel
from mu_mix.gui.export_dialog import ExportDialog, ExportOptions
from mu_mix.gui.log_dialog import LogDialog
from mu_mix.gui.start_overlay import StartOverlay
from mu_mix.gui.transport_bar import TransportBar, format_time
from mu_mix.gui.waveform import WaveformView
from mu_mix.gui.workers import (
    GpuStatus,
    LoadedTrack,
    SeparatorFactory,
    Worker,
    demucs_factory,
    export_worker,
    gpu_worker,
    load_worker,
    separation_worker,
)
from mu_mix.project import ProjectSettings, load_project, save_project
from mu_mix.separation.base import STEM_NAMES, SeparationMode
from mu_mix.stems import default_output_root, find_existing, safe_name

UI_FPS = 30
SEEK_STEP_SEC = 5.0
SAVE_DELAY_MS = 1000

STAGED = "staged"  # 段階モード（GUI だけの概念: 高速 → 裏で高品質）
MODE_CHOICES: list[tuple[str, object]] = [
    ("段階（おすすめ）", STAGED),
    ("高速", SeparationMode.FAST),
    ("高品質", SeparationMode.HQ),
]
MODE_TIP = (
    "段階: まず高速版ですぐ使い始め、裏で作った高品質版に自動で切り替え\n"
    "高速: 早く終わる\n"
    "高品質: 時間はかかるがパートの混ざりが少ない"
)


log = logging.getLogger(__name__)


GPU_HELP_URL = "https://github.com/YukiShima1010/mu-mix/blob/main/docs/setup/install-windows.md"


class JobRow(QWidget):
    """ステータス行の 1 つの処理（ラベル・進捗バー・残り時間・キャンセル）。"""

    def __init__(self, bar_width: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = ElidedLabel("")
        self.label.setObjectName("sub")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(bar_width)
        self.eta = QLabel("")
        self.eta.setObjectName("sub")
        self.eta.setFont(theme.mono_font(11))
        self.cancel = QPushButton("キャンセル")
        self.cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(self.label, stretch=1)
        lay.addWidget(self.bar)
        lay.addWidget(self.eta)
        lay.addWidget(self.cancel)
        self.started = 0.0

    def start(self, message: str, show_progress: bool) -> None:
        self.started = time.monotonic()
        self.label.setText(message)
        self.bar.setValue(0)
        self.bar.setVisible(show_progress)
        self.eta.setVisible(show_progress)
        self.eta.setText("")
        self.cancel.setVisible(True)
        self.cancel.setEnabled(True)
        self.setVisible(True)

    def set_progress(self, value: float) -> None:
        self.bar.setValue(int(value * 1000))
        elapsed = time.monotonic() - self.started
        if 0.03 <= value < 1.0:
            rest = f"残り約 {format_time(elapsed / value - elapsed)}"
        else:
            rest = "残り 計算中"
        self.eta.setText(f"{value * 100:4.0f}%  経過 {format_time(elapsed)}  {rest}")

    def stop(self, message: str = "") -> None:
        self.bar.setVisible(False)
        self.eta.setVisible(False)
        self.cancel.setVisible(False)
        self.label.setText(message)


class MainWindow(QMainWindow):
    def __init__(
        self,
        output_root: Path | None = None,
        separator_factory: SeparatorFactory = demucs_factory,
        stream_factory=None,
    ) -> None:
        super().__init__()
        self.output_root = output_root or default_output_root()
        self.separator_factory = separator_factory
        self.stream_factory = stream_factory
        self.player: Player | None = None
        self.track: LoadedTrack | None = None
        self.worker: Worker | None = None  # 前面の処理（分離・読み込み・書き出し）
        self.bg_worker: Worker | None = None  # 段階モードの裏の高品質分離
        self.loop: tuple[float, float] | None = None
        self.loop_enabled = False
        self._restoring = False
        self._opening: Path | None = None  # 開こうとしている曲（分離中は削除させない）
        self.gpu = GpuStatus()
        self.gpu_probe: Worker | None = None

        self.setWindowTitle("mu-mix")
        self.setMinimumSize(1000, 600)  # U-05
        self.resize(1180, 720)
        self.setAcceptDrops(True)  # F-02
        self._build()
        self._connect()
        self._set_loaded(False)

        self.timer = QTimer(self)
        self.timer.setInterval(int(1000 / UI_FPS))
        self.timer.timeout.connect(self._tick)
        self.timer.start()

        self.save_timer = QTimer(self)  # P-01: 変更から 1 秒後に保存
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(SAVE_DELAY_MS)
        self.save_timer.timeout.connect(self.save_settings)

    # ================= 画面の組み立て =================
    def _build(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(12)

        header = QHBoxLayout()
        logo = QPushButton("mu-mix")
        logo.setToolTip("スタート画面を開く（F1）")
        logo.setCursor(Qt.CursorShape.PointingHandCursor)
        logo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        logo.setStyleSheet(
            f"QPushButton {{ color: {theme.ACCENT}; font-size: 20px; font-weight: 800;"
            " background: transparent; border: none; padding: 0; }"
        )
        logo.clicked.connect(self.show_start)
        self.title_label = ElidedLabel("曲が開かれていません")
        self.title_label.setObjectName("title")
        self.info_label = QLabel("")
        self.info_label.setObjectName("sub")
        mode_label = QLabel("分離モード")
        mode_label.setObjectName("sub")
        self.mode_combo = QComboBox()
        for label, value in MODE_CHOICES:
            self.mode_combo.addItem(label, value)
        self.mode_combo.setToolTip(MODE_TIP)
        self.mode_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.export_btn = QPushButton("書き出し")
        self.export_btn.setToolTip(
            "今の音量バランスで 1 つのファイルに書き出す（WAV / MP3 / FLAC）"
        )
        self.open_btn = QPushButton("開く")
        self.cache_btn = QPushButton("データ整理")
        self.cache_btn.setToolTip("保存した分離結果を削除して、ディスクの空きを増やす")
        self.device_btn = QPushButton("処理: CPU")
        self.device_btn.setToolTip("分離に CPU と GPU のどちらを使うか（次の分離から反映）")
        self.device_menu = QMenu(self.device_btn)
        self.device_btn.setMenu(self.device_menu)
        self.device_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.log_btn = QPushButton("ログ")
        self.log_btn.setToolTip("動作の記録とエラーを確認する")
        for b in (self.log_btn, self.cache_btn, self.export_btn, self.open_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header.addWidget(logo)
        header.addSpacing(16)
        header.addWidget(self.title_label)
        header.addSpacing(8)
        header.addWidget(self.info_label)
        header.addStretch()
        header.addWidget(mode_label)
        header.addWidget(self.mode_combo)
        header.addSpacing(8)
        header.addWidget(self.export_btn)
        header.addWidget(self.open_btn)
        root.addLayout(header)

        self.waveform = WaveformView()
        root.addWidget(self.waveform)
        self.transport = TransportBar()
        self.reset_btn = self.transport.reset_btn
        root.addWidget(self.transport)

        self.stack = QStackedWidget()
        hint = QLabel(
            "曲をここにドラッグ＆ドロップするか、［開く］を押してください\n\n"
            "WAV / MP3 / FLAC / M4A / AIFF（15 分まで）"
        )
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_frame = QFrame()
        hint_frame.setObjectName("panel")
        QVBoxLayout(hint_frame).addWidget(hint)
        self.stack.addWidget(hint_frame)

        mixer = QWidget()
        mix_lay = QHBoxLayout(mixer)
        mix_lay.setContentsMargins(0, 0, 0, 0)
        mix_lay.setSpacing(10)
        self.strips: dict[str, ChannelStrip] = {}
        for name in STEM_NAMES:
            strip = ChannelStrip(name)
            self.strips[name] = strip
            mix_lay.addWidget(strip, stretch=1)
        sep = QFrame()
        sep.setFixedWidth(2)
        sep.setStyleSheet(f"background: {theme.BORDER};")
        mix_lay.addWidget(sep)
        self.master_strip = ChannelStrip("master")
        mix_lay.addWidget(self.master_strip, stretch=1)
        self.stack.addWidget(mixer)
        root.addWidget(self.stack, stretch=1)

        # ステータス: 前面の処理 / 裏の高品質分離（段階モード）
        self.job_row = JobRow(280)
        self.bg_row = JobRow(160)
        status_line = QHBoxLayout()
        status_line.addWidget(self.job_row, stretch=1)
        status_line.addWidget(self.device_btn)
        status_line.addWidget(self.cache_btn)
        status_line.addWidget(self.log_btn)
        root.addLayout(status_line)
        root.addWidget(self.bg_row)
        self.job_row.stop()
        self.bg_row.stop()
        self.bg_row.setVisible(False)
        # 旧名（M3 のテスト・コードとの互換）
        self.status_label = self.job_row.label
        self.progress = self.job_row.bar

        self.setCentralWidget(central)
        self._update_device_ui()
        self.start_screen = StartOverlay(self, central)

        open_action = QAction("開く", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.choose_file)
        self.addAction(open_action)

    def _connect(self) -> None:
        self.open_btn.clicked.connect(self.choose_file)
        self.cache_btn.clicked.connect(self.manage_cache)
        self.log_btn.clicked.connect(self.show_log)
        self.export_btn.clicked.connect(self.export)
        self.reset_btn.clicked.connect(self.reset_settings)
        self.job_row.cancel.clicked.connect(self.cancel_job)
        self.bg_row.cancel.clicked.connect(self.cancel_background)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        t = self.transport
        t.playToggled.connect(self.toggle_play)
        t.stopRequested.connect(self.stop)
        t.setARequested.connect(lambda: self._set_loop_point(0))
        t.setBRequested.connect(lambda: self._set_loop_point(1))
        t.loopToggled.connect(self.set_loop_enabled)
        t.speedChanged.connect(self._on_speed)

        self.waveform.seekRequested.connect(self.seek)
        self.waveform.loopSelected.connect(self._on_loop_selected)
        self.waveform.loopCleared.connect(lambda: self.set_loop(None))

        for strip in [*self.strips.values(), self.master_strip]:
            strip.gainChanged.connect(self._on_gain)
            strip.muteToggled.connect(self._on_mute)
            strip.soloToggled.connect(self._on_solo)

        shortcuts = [
            (Qt.Key.Key_Space, self.toggle_play),
            (Qt.Key.Key_Home, lambda: self.seek(0)),
            (Qt.Key.Key_Left, lambda: self._seek_relative(-SEEK_STEP_SEC)),
            (Qt.Key.Key_Right, lambda: self._seek_relative(SEEK_STEP_SEC)),
            (Qt.Key.Key_L, lambda: self.set_loop_enabled(not self.loop_enabled)),
            (Qt.Key.Key_BracketLeft, lambda: self._set_loop_point(0)),
            (Qt.Key.Key_BracketRight, lambda: self._set_loop_point(1)),
        ]
        self.shortcuts = []
        for key, fn in shortcuts:
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(fn)
            self.shortcuts.append(sc)
        QShortcut(QKeySequence(Qt.Key.Key_F1), self).activated.connect(self.show_start)
        self.start_screen.openRequested.connect(self.choose_file)
        self.start_screen.closed.connect(lambda: self._set_shortcuts(True))

    # ================= スタート画面 =================
    def show_start(self) -> None:
        # スタート画面の矢印キー（スライド送り）を、再生操作のショートカットに取られないようにする
        self._set_shortcuts(False)
        self.start_screen.popup()

    def _set_shortcuts(self, enabled: bool) -> None:
        for sc in self.shortcuts:
            sc.setEnabled(enabled)

    # ================= 曲を開く =================
    def choose_file(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
        path, _ = QFileDialog.getOpenFileName(
            self, "曲を開く", str(Path.home()), f"音声ファイル ({exts})"
        )
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> None:
        self.start_screen.dismiss()
        if self._busy():
            ans = QMessageBox.question(
                self, "mu-mix", "実行中の処理をキャンセルして、新しい曲を開きますか？"
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            self.cancel_job()
            self.worker.wait()
        log.info("曲を開く: %s", path.name)
        try:
            info = probe(path)
        except AudioLoadError as e:
            self._error(str(e))
            return
        if info.duration_sec > MAX_DURATION_SEC:  # F-05
            self._error(
                f"曲が長すぎます（{format_time(info.duration_sec)}）。"
                f"{MAX_DURATION_SEC // 60} 分までの曲を選んでください。"
            )
            return
        # 前の曲の設定を保存し、裏の処理（高速版はもう使えている）は確認なしで止める
        self.save_settings()
        self.cancel_background(wait=True)
        self._opening = path
        self.title_label.setText(path.stem)
        self.info_label.setText(
            f"{format_time(info.duration_sec)}  ·  {info.samplerate / 1000:g} kHz"
            f"  ·  {info.channels}ch"
        )
        self._open_with_choice(path, self.current_choice())

    def current_choice(self):
        return self.mode_combo.currentData()

    def current_mode(self) -> SeparationMode:
        """M3 互換: 段階モードは最初に作る高速版として扱う。"""
        c = self.current_choice()
        return SeparationMode.FAST if c == STAGED else c

    def _open_with_choice(self, path: Path, choice) -> None:
        """S-03 / S-08: 保存済みのステムを優先し、無ければ分離する。新しい Player を作る。"""
        if choice == STAGED:
            if find_existing(self.output_root, path, SeparationMode.HQ) is not None:
                self._load_or_separate(path, SeparationMode.HQ, self._on_loaded)
            else:
                self._load_or_separate(path, SeparationMode.FAST, self._on_loaded_then_hq)
        else:
            self._load_or_separate(path, choice, self._on_loaded)

    def _load_or_separate(
        self, path: Path, mode: SeparationMode, on_done: Callable[[LoadedTrack], None]
    ) -> None:
        existing = find_existing(self.output_root, path, mode)
        if existing is not None:
            worker = load_worker(path, existing)
            self._run(worker, f"保存済みの{mode.label_ja}版を読み込み中…", False, on_done)
        else:
            worker = separation_worker(path, mode, self.output_root, self.separator_factory)
            self._run(worker, "準備中…", True, on_done)

    def _run(
        self, worker: Worker, message: str, show_progress: bool, on_done: Callable[[object], None]
    ) -> None:
        self.worker = worker
        job = worker.events
        job.progress.connect(self.job_row.set_progress)
        job.stage.connect(self.job_row.label.setText)
        job.finished.connect(lambda result: self._finish_job(on_done, result))
        job.failed.connect(self._on_failed)
        job.cancelled.connect(self._on_cancelled)
        self.job_row.start(message, show_progress)
        self._update_buttons()
        worker.start()

    def _finish_job(self, on_done: Callable[[object], None], result: object) -> None:
        self.job_row.stop()
        on_done(result)
        self._update_buttons()

    def cancel_job(self) -> None:
        if self.worker is not None and self.worker.is_running():
            self.worker.cancel()
            self.job_row.label.setText("キャンセルしています…（区切りのよいところで止まります）")
            self.job_row.cancel.setEnabled(False)

    def _on_failed(self, message: str) -> None:
        self.job_row.stop("エラーが発生しました")
        self._update_buttons()
        self._error(message)

    def _on_cancelled(self) -> None:
        self.job_row.stop("キャンセルしました")
        self._update_buttons()

    # ---- 読み込み完了 ----
    def _on_loaded(self, track: LoadedTrack) -> None:
        """新しい Player を作ってミキサーを表示し、保存された設定を復元する。"""
        if self.player is not None:
            self.player.close()
        self.track = track
        self.player = Player(track.stems, track.samplerate, stream_factory=self.stream_factory)
        for strip in [*self.strips.values(), self.master_strip]:
            strip.reset()
        self.transport.reset()
        self.loop, self.loop_enabled = None, False
        self.waveform.set_track(track.peaks, self.player.duration_sec)
        self._set_loaded(True)
        mode = track.stem_set.mode.label_ja
        msg = f"保存済みの{mode}版を使っています" if track.reused else f"{mode}モードで分離しました"
        restored = self.restore_settings()
        if restored:
            msg += "。前回の設定を復元しました"
        self.job_row.stop(f"{msg}（保存先: {track.stem_set.directory}）")
        self.setWindowTitle(f"{track.source.stem} — mu-mix")

    def _on_loaded_then_hq(self, track: LoadedTrack) -> None:
        """段階モード: 高速版で使い始め、裏で高品質版を作る。"""
        self._on_loaded(track)
        self.start_background_hq()

    # ================= 段階モード: 裏の高品質分離 =================
    def start_background_hq(self) -> None:
        if self.track is None or self.track.stem_set.mode == SeparationMode.HQ:
            return
        source = self.track.source
        worker = separation_worker(
            source, SeparationMode.HQ, self.output_root, self.separator_factory, background=True
        )
        self.bg_worker = worker
        job = worker.events
        job.progress.connect(self.bg_row.set_progress)
        job.finished.connect(self._on_background_done)
        job.failed.connect(lambda m: self._on_background_end(f"高品質版を作れませんでした: {m}"))
        job.cancelled.connect(
            lambda: self._on_background_end("高品質版の作成を中止しました（高速版で使えます）")
        )
        self.bg_row.start("高品質版を裏で作成中…（再生・調整はそのまま続けられます）", True)
        worker.start()

    def cancel_background(self, wait: bool = False) -> None:
        if self.bg_worker is not None and self.bg_worker.is_running():
            self.bg_worker.cancel()
            self.bg_row.cancel.setEnabled(False)
            if wait:
                self.bg_worker.wait()

    def _on_background_done(self, track: LoadedTrack) -> None:
        if self.track is None or self.player is None or track.source != self.track.source:
            self._on_background_end("")
            return
        self.swap_stems(track)
        self._on_background_end("高品質版に切り替えました")

    def _on_background_end(self, message: str) -> None:
        self.bg_row.stop(message)
        self.bg_row.setVisible(bool(message))

    def swap_stems(self, track: LoadedTrack) -> None:
        """再生位置・設定を保ったままステムを差し替える（Player は作り直さない）。"""
        self.player.replace_stems(track.stems)
        self.track = track
        self.waveform.set_peaks(track.peaks)

    def _on_mode_changed(self) -> None:
        if self.track is None or self._busy():
            return
        choice = self.current_choice()
        want = SeparationMode.HQ if choice == STAGED else choice
        if self.track.stem_set.mode == want:
            return
        source = self.track.source
        self.cancel_background(wait=True)
        if choice == STAGED:
            if find_existing(self.output_root, source, SeparationMode.HQ) is not None:
                self._load_or_separate(source, SeparationMode.HQ, self.swap_stems)
            else:
                self.start_background_hq()
            return
        if find_existing(self.output_root, source, want) is None:
            ans = QMessageBox.question(
                self,
                "mu-mix",
                f"この曲の{want.label_ja}版はまだありません。{want.label_ja}モードで分離しますか？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._load_or_separate(source, want, self.swap_stems)

    # ================= CPU / GPU の切り替え（S-10） =================
    def detect_gpu(self, worker: Worker | None = None) -> None:
        """起動時に呼ぶ。使える GPU を裏で調べる。"""
        self.gpu_probe = worker or gpu_worker()
        self.gpu_probe.events.finished.connect(self._on_gpu_detected)
        self.gpu_probe.events.failed.connect(lambda _: self._on_gpu_detected(GpuStatus()))
        self.device_btn.setText("処理: 確認中")
        self.device_btn.setEnabled(False)
        self.gpu_probe.start()

    def _on_gpu_detected(self, status: GpuStatus) -> None:
        self.gpu = status
        if status.kind:
            log.info("使える GPU: %s（%s）", status.name, status.kind)
        else:
            log.info("使える GPU はありません（検出: %s）", status.unusable or "なし")
        self.device_btn.setEnabled(True)
        self._update_device_ui()
        if status.kind not in (None, "mps") and prefs.device_choice() is None:
            self.set_device("gpu" if self.ask_use_gpu(status.name) else "cpu")

    def ask_use_gpu(self, name: str) -> bool:
        box = QMessageBox(
            QMessageBox.Icon.Question,
            "mu-mix",
            f"対応した GPU が見つかりました（{name}）。\n"
            "CPU から GPU に切り替えますか？\n\n"
            "画面右下の［処理］で、いつでも戻せます。",
            parent=self,
        )
        yes = box.addButton("GPU に切り替える", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("CPU のまま", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def using_gpu(self) -> bool:
        choice = prefs.device_choice()
        return self.gpu.kind is not None and (
            choice == "gpu" or (choice is None and self.gpu.kind == "mps")
        )

    def set_device(self, choice: str) -> None:
        prefs.set_device_choice(choice)
        log.info("処理デバイスの設定: %s", choice.upper())
        self._update_device_ui()

    def _update_device_ui(self) -> None:
        use_gpu = self.using_gpu()
        self.device_btn.setText("処理: GPU" if use_gpu else "処理: CPU")
        menu = self.device_menu
        menu.clear()
        group = QActionGroup(menu)
        gpu_text = f"GPU（{self.gpu.name}）" if self.gpu.kind else "GPU（使えません）"
        for choice, text in (("cpu", "CPU"), ("gpu", gpu_text)):
            action = menu.addAction(text)
            action.setData(choice)
            action.setCheckable(True)
            action.setChecked((choice == "gpu") == use_gpu)
            action.setEnabled(choice == "cpu" or self.gpu.kind is not None)
            action.triggered.connect(lambda _=False, c=choice: self.set_device(c))
            group.addAction(action)
        if self.gpu.unusable:
            menu.addSeparator()
            menu.addAction(f"{self.gpu.unusable} は、この版では使えません").setEnabled(False)
            menu.addAction("GPU を使う方法を開く").triggered.connect(
                lambda _=False: QDesktopServices.openUrl(QUrl(GPU_HELP_URL))
            )

    # ================= 保存データの整理（E-05） =================
    def songs_in_use(self) -> set[str]:
        """開いている曲と、処理中の曲のフォルダ名。"""
        sources = [self.track.source] if self.track else []
        if self._opening is not None and self._busy():
            sources.append(self._opening)
        return {safe_name(s.stem) for s in sources}

    def manage_cache(self) -> None:
        CacheDialog(self.output_root, self.songs_in_use(), self).exec()

    def show_log(self) -> None:
        LogDialog(self).exec()

    # ================= 書き出し（X-01〜X-04） =================
    def export(self) -> None:
        if self.track is None or self.player is None or self._busy():
            return
        opts = self.ask_export_options()
        if opts is None:
            return
        path = self.ask_export_path()
        if path is None:
            return
        speed = self.ui_speed() if opts.apply_speed else 1.0
        region = self.loop if (opts.region_only and self.loop) else None
        worker = export_worker(
            path,
            self.track.stems,
            self.track.samplerate,
            copy.deepcopy(self.player.state),
            speed,
            region,
        )
        self._run(worker, f"書き出し中… {path.name}", True, self._on_exported)

    def ask_export_options(self) -> ExportOptions | None:
        dlg = ExportDialog(self.ui_speed(), self.loop, self.loop_enabled, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return dlg.options()

    def ask_export_path(self) -> Path | None:
        default_dir = self.output_root / safe_name(self.track.source.stem)
        default = default_dir / f"{safe_name(self.track.source.stem)}_mix.wav"
        filters = "WAV（高音質）(*.wav);;MP3 (*.mp3);;FLAC（可逆圧縮）(*.flac)"
        path, selected = QFileDialog.getSaveFileName(self, "書き出し", str(default), filters)
        if not path:
            return None
        p = Path(path)
        if p.suffix.lower() not in FORMATS:
            ext = ".mp3" if "mp3" in selected else ".flac" if "flac" in selected else ".wav"
            p = p.with_suffix(p.suffix + ext) if p.suffix else p.with_suffix(ext)
        return p

    def _on_exported(self, path: Path) -> None:
        log.info("書き出し完了: %s", path.name)
        self.job_row.stop(f"書き出しました: {path}")

    # ================= 設定の保存と復元（P-01） =================
    def ui_speed(self) -> float:
        """画面の速度スライダーの値。Player への反映は再生スレッド経由なので、こちらを正とする。"""
        return self.transport.speed_slider.value() * 5 / 100

    def current_settings(self) -> ProjectSettings | None:
        if self.player is None:
            return None
        return ProjectSettings(
            mixer=copy.deepcopy(self.player.state),
            speed=self.ui_speed(),
            loop=self.loop,
            loop_enabled=self.loop_enabled,
            position_sec=self.player.position_sec,
        )

    def schedule_save(self) -> None:
        if not self._restoring and self.track is not None:
            self.save_timer.start()

    def save_settings(self) -> None:
        self.save_timer.stop()
        settings = self.current_settings()
        if settings is None or self.track is None:
            return
        try:
            save_project(self.output_root, self.track.source, settings)
        except OSError as e:
            self.job_row.label.setText(f"設定を保存できませんでした: {e}")

    def restore_settings(self) -> bool:
        if self.track is None:
            return False
        settings = load_project(self.output_root, self.track.source)
        if settings is None or settings.is_default():
            return False
        self.apply_settings(settings)
        return True

    def apply_settings(self, s: ProjectSettings) -> None:
        self._restoring = True
        try:
            self.player.renderer.state = copy.deepcopy(s.mixer)
            for name, strip in self.strips.items():
                strip.set_state(s.mixer.gains_db[name], s.mixer.mutes[name], s.mixer.solos[name])
            self.master_strip.set_state(s.mixer.master_db)
            self.transport.speed_slider.setValue(round(s.speed * 20))
            self.player.set_speed(s.speed)
            if s.loop is not None and s.loop[1] <= self.player.duration_sec + 0.01:
                self.set_loop(s.loop, enable=s.loop_enabled)
            else:
                self.set_loop(None)
            if 0 < s.position_sec < self.player.duration_sec:
                self.seek(s.position_sec)
        finally:
            self._restoring = False

    def reset_settings(self) -> None:
        if self.player is None:
            return
        self.apply_settings(ProjectSettings(mixer=MixerState()))
        self.seek(self.player.position_sec)
        self.schedule_save()
        self.job_row.label.setText("設定をリセットしました")

    # ================= 再生操作 =================
    def toggle_play(self) -> None:
        if self.player is None:
            return
        if self.player.playing:
            self.player.pause()
        else:
            try:
                self.player.play()
            except PlayerError as e:
                self._error(str(e))
        self.transport.set_playing(self.player.playing)

    def stop(self) -> None:
        if self.player is not None:
            self.player.stop()
            self.transport.set_playing(False)

    def seek(self, sec: float) -> None:
        if self.player is not None:
            self.player.seek(max(0.0, min(sec, self.player.duration_sec)))
            self.waveform.set_position(sec)

    def _seek_relative(self, delta: float) -> None:
        if self.player is not None:
            self.seek(self.player.position_sec + delta)

    def _on_gain(self, stem: str, db) -> None:
        if self.player is not None:
            self.player.set_gain_db(stem, db)
            self.schedule_save()

    def _on_mute(self, stem: str, on: bool) -> None:
        if self.player is not None:
            self.player.set_mute(stem, on)
            self.schedule_save()

    def _on_solo(self, stem: str, on: bool) -> None:
        if self.player is not None:
            self.player.set_solo(stem, on)
            self.schedule_save()

    def _on_speed(self, speed: float) -> None:
        if self.player is not None:
            self.player.set_speed(speed)
            self.schedule_save()

    # ---- A-B ループ ----
    def set_loop(self, loop: tuple[float, float] | None, enable: bool | None = None) -> None:
        if self.player is None:
            return
        if loop is not None and loop[1] - loop[0] < 0.1:
            return
        self.loop = loop
        self.player.set_loop(*(loop if loop else (None,)))
        if enable is not None:
            self.loop_enabled = enable and loop is not None
        if loop is None:
            self.loop_enabled = False
        self.player.enable_loop(self.loop_enabled)
        self._sync_loop_ui()
        self.schedule_save()

    def set_loop_enabled(self, on: bool) -> None:
        if self.player is None or self.loop is None:
            self.loop_enabled = False
        else:
            self.loop_enabled = on
            self.player.enable_loop(on)
        self._sync_loop_ui()
        self.schedule_save()

    def _on_loop_selected(self, a: float, b: float) -> None:
        self.set_loop((a, b), enable=True)

    def _set_loop_point(self, which: int) -> None:
        if self.player is None:
            return
        pos = self.player.position_sec
        a, b = self.loop if self.loop else (0.0, self.player.duration_sec)
        a, b = (pos, b) if which == 0 else (a, pos)
        if b - a >= 0.1:
            self.set_loop((a, b), enable=True)
        else:
            self.job_row.label.setText("A 点は B 点より前にしてください")

    def _sync_loop_ui(self) -> None:
        self.waveform.set_loop(self.loop, self.loop_enabled)
        self.transport.set_loop(self.loop, self.loop_enabled)

    # ================= 定期更新 =================
    def _tick(self) -> None:
        if self.player is None:
            return
        pos = self.player.position_sec
        self.waveform.set_position(pos)
        self.transport.set_time(pos, self.player.duration_sec)
        self.transport.set_playing(self.player.playing)
        levels = self.player.levels() if self.player.playing else {}
        for name, strip in self.strips.items():
            strip.fader.set_level(levels.get(name, 0.0))
        self.master_strip.fader.set_level(levels.get("master", 0.0))

    # ================= 補助 =================
    def _busy(self) -> bool:
        return self.worker is not None and self.worker.is_running()

    def _set_loaded(self, loaded: bool) -> None:
        self.stack.setCurrentIndex(1 if loaded else 0)
        self.transport.setEnabled(loaded)
        self.waveform.setEnabled(loaded)
        self._update_buttons()

    def _update_buttons(self) -> None:
        loaded = self.track is not None
        self.export_btn.setEnabled(loaded and not self._busy())
        self.reset_btn.setEnabled(loaded)

    def _error(self, message: str) -> None:
        log.error("画面に表示したエラー: %s", message)
        QMessageBox.warning(self, "mu-mix", message)

    # ================= ドラッグ＆ドロップ（F-02） =================
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.open_file(Path(urls[0].toLocalFile()))

    def closeEvent(self, e) -> None:  # noqa: N802
        self.save_settings()
        for w in (self.worker, self.bg_worker, self.gpu_probe):
            if w is not None and w.is_running():
                w.cancel()
                w.wait(5000)
        if self.player is not None:
            self.player.close()
        super().closeEvent(e)
