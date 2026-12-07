"""メイン画面（M3）。部品・Player・ワーカーをつなぐ。"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from mu_mix.audio.io import MAX_DURATION_SEC, SUPPORTED_EXTENSIONS, AudioLoadError, probe
from mu_mix.audio.player import Player, PlayerError
from mu_mix.gui import theme
from mu_mix.gui.channel_strip import ChannelStrip
from mu_mix.gui.transport_bar import TransportBar, format_time
from mu_mix.gui.waveform import WaveformView
from mu_mix.gui.workers import (
    LoadedTrack,
    SeparatorFactory,
    Worker,
    demucs_factory,
    load_worker,
    separation_worker,
)
from mu_mix.separation.base import STEM_NAMES, SeparationMode
from mu_mix.stems import default_output_root, find_existing

UI_FPS = 30
SEEK_STEP_SEC = 5.0
GUI_MODES = [SeparationMode.FAST, SeparationMode.HQ]  # 段階モードは M4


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
        self.worker: Worker | None = None
        self.pending_source: Path | None = None
        self.loop: tuple[float, float] | None = None
        self.loop_enabled = False
        self._job_started = 0.0
        self._job_progress = 0.0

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

    # ================= 画面の組み立て =================
    def _build(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(12)

        # ヘッダー
        header = QHBoxLayout()
        logo = QLabel("mu-mix")
        logo.setStyleSheet(f"color: {theme.ACCENT}; font-size: 20px; font-weight: 800;")
        self.title_label = QLabel("曲が開かれていません")
        self.title_label.setObjectName("title")
        self.info_label = QLabel("")
        self.info_label.setObjectName("sub")
        mode_label = QLabel("分離モード")
        mode_label.setObjectName("sub")
        self.mode_combo = QComboBox()
        for m in GUI_MODES:
            self.mode_combo.addItem(m.label_ja, m)
        self.mode_combo.setToolTip(
            "高速: 早く終わる / 高品質: 時間はかかるがパートの混ざりが少ない"
        )
        self.mode_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_btn = QPushButton("開く…")
        self.open_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header.addWidget(logo)
        header.addSpacing(16)
        header.addWidget(self.title_label)
        header.addSpacing(8)
        header.addWidget(self.info_label)
        header.addStretch()
        header.addWidget(mode_label)
        header.addWidget(self.mode_combo)
        header.addWidget(self.open_btn)
        root.addLayout(header)

        # 波形 + 再生バー
        self.waveform = WaveformView()
        root.addWidget(self.waveform)
        self.transport = TransportBar()
        root.addWidget(self.transport)

        # ミキサー（曲を開く前は案内を表示）
        self.stack = QStackedWidget()
        hint = QLabel(
            "曲をここにドラッグ＆ドロップするか、［開く…］を押してください\n\n"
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

        # ステータス行（分離の進捗）
        status = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("sub")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(280)
        self.eta_label = QLabel("")
        self.eta_label.setObjectName("sub")
        self.eta_label.setFont(theme.mono_font(11))
        self.cancel_btn = QPushButton("キャンセル")
        self.cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        status.addWidget(self.status_label, stretch=1)
        status.addWidget(self.progress)
        status.addWidget(self.eta_label)
        status.addWidget(self.cancel_btn)
        root.addLayout(status)
        self._show_job(False)

        self.setCentralWidget(central)

        open_action = QAction("開く…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.choose_file)
        self.addAction(open_action)

    def _connect(self) -> None:
        self.open_btn.clicked.connect(self.choose_file)
        self.cancel_btn.clicked.connect(self.cancel_job)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        t = self.transport
        t.playToggled.connect(self.toggle_play)
        t.stopRequested.connect(self.stop)
        t.setARequested.connect(lambda: self._set_loop_point(0))
        t.setBRequested.connect(lambda: self._set_loop_point(1))
        t.loopToggled.connect(self.set_loop_enabled)
        t.speedChanged.connect(lambda s: self.player and self.player.set_speed(s))

        self.waveform.seekRequested.connect(self.seek)
        self.waveform.loopSelected.connect(self._on_loop_selected)
        self.waveform.loopCleared.connect(lambda: self.set_loop(None))

        for strip in [*self.strips.values(), self.master_strip]:
            strip.gainChanged.connect(self._on_gain)
            strip.muteToggled.connect(lambda s, on: self.player and self.player.set_mute(s, on))
            strip.soloToggled.connect(lambda s, on: self.player and self.player.set_solo(s, on))

        shortcuts = [
            (Qt.Key.Key_Space, self.toggle_play),
            (Qt.Key.Key_Home, lambda: self.seek(0)),
            (Qt.Key.Key_Left, lambda: self._seek_relative(-SEEK_STEP_SEC)),
            (Qt.Key.Key_Right, lambda: self._seek_relative(SEEK_STEP_SEC)),
            (Qt.Key.Key_L, lambda: self.set_loop_enabled(not self.loop_enabled)),
            (Qt.Key.Key_BracketLeft, lambda: self._set_loop_point(0)),
            (Qt.Key.Key_BracketRight, lambda: self._set_loop_point(1)),
        ]
        for key, fn in shortcuts:
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(fn)

    # ================= 曲を開く =================
    def choose_file(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
        path, _ = QFileDialog.getOpenFileName(
            self, "曲を開く", str(Path.home()), f"音声ファイル ({exts})"
        )
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> None:
        if self.worker is not None and self.worker.is_running():
            ans = QMessageBox.question(
                self, "mu-mix", "分離中の処理をキャンセルして、新しい曲を開きますか？"
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            self.cancel_job()
            self.worker.wait()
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
        self.pending_source = path
        self.title_label.setText(path.stem)
        self.info_label.setText(
            f"{format_time(info.duration_sec)}  ·  {info.samplerate / 1000:g} kHz"
            f"  ·  {info.channels}ch"
        )
        self._start_for(path, self.current_mode())

    def current_mode(self) -> SeparationMode:
        return self.mode_combo.currentData()

    def _start_for(self, path: Path, mode: SeparationMode) -> None:
        existing = find_existing(self.output_root, path, mode)
        if existing is not None:
            worker = load_worker(path, existing)
            self._run_worker(
                worker, f"保存済みの{mode.label_ja}版を読み込み中…", show_progress=False
            )
        else:
            worker = separation_worker(path, mode, self.output_root, self.separator_factory)
            self._run_worker(worker, "準備中…", show_progress=True)

    def _run_worker(self, worker: Worker, message: str, show_progress: bool) -> None:
        self.worker = worker
        job = worker.job
        job.progress.connect(self._on_progress)
        job.stage.connect(self.status_label.setText)
        job.finished.connect(self._on_loaded)
        job.failed.connect(self._on_failed)
        job.cancelled.connect(self._on_cancelled)
        self._job_started = time.monotonic()
        self._job_progress = 0.0
        self.progress.setValue(0)
        self.status_label.setText(message)
        self._show_job(True, show_progress)
        worker.start()

    def cancel_job(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.status_label.setText("キャンセルしています…（区切りのよいところで止まります）")
            self.cancel_btn.setEnabled(False)

    def _on_progress(self, value: float) -> None:
        self._job_progress = value
        self.progress.setValue(int(value * 1000))
        elapsed = time.monotonic() - self._job_started
        if value >= 0.03 and value < 1.0:
            remain = elapsed / value - elapsed
            self.eta_label.setText(
                f"{value * 100:4.0f}%  経過 {format_time(elapsed)}  残り約 {format_time(remain)}"
            )
        else:
            self.eta_label.setText(f"{value * 100:4.0f}%  経過 {format_time(elapsed)}  残り 計算中")

    def _on_loaded(self, track: LoadedTrack) -> None:
        self._show_job(False)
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
        self.status_label.setText(f"{msg}（保存先: {track.stem_set.directory}）")
        self.setWindowTitle(f"{track.source.stem} — mu-mix")

    def _on_failed(self, message: str) -> None:
        self._show_job(False)
        self.status_label.setText("エラーが発生しました")
        self._error(message)

    def _on_cancelled(self) -> None:
        self._show_job(False)
        self.status_label.setText("分離をキャンセルしました")

    def _on_mode_changed(self) -> None:
        if self.track is None or (self.worker is not None and self.worker.is_running()):
            return
        mode = self.current_mode()
        if self.track.stem_set.mode == mode:
            return
        source = self.track.source
        if find_existing(self.output_root, source, mode) is None:
            ans = QMessageBox.question(
                self,
                "mu-mix",
                f"この曲の{mode.label_ja}版はまだありません。{mode.label_ja}モードで分離しますか？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(GUI_MODES.index(self.track.stem_set.mode))
                self.mode_combo.blockSignals(False)
                return
        self._start_for(source, mode)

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

    def set_loop_enabled(self, on: bool) -> None:
        if self.player is None or self.loop is None:
            self.loop_enabled = False
        else:
            self.loop_enabled = on
            self.player.enable_loop(on)
        self._sync_loop_ui()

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
            self.status_label.setText("A 点は B 点より前にしてください")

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
    def _set_loaded(self, loaded: bool) -> None:
        self.stack.setCurrentIndex(1 if loaded else 0)
        self.transport.setEnabled(loaded)
        self.waveform.setEnabled(loaded)

    def _show_job(self, on: bool, show_progress: bool = True) -> None:
        self.progress.setVisible(on and show_progress)
        self.eta_label.setVisible(on and show_progress)
        self.eta_label.setText("")
        self.cancel_btn.setVisible(on)
        self.cancel_btn.setEnabled(True)

    def _error(self, message: str) -> None:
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
        if self.worker is not None and self.worker.is_running():
            self.worker.cancel()
            self.worker.wait(5000)
        if self.player is not None:
            self.player.close()
        super().closeEvent(e)
