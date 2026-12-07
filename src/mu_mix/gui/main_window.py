"""メイン画面（M3, M4, M6, M7）。部品・Player・ワーカーをつなぐ。"""

from __future__ import annotations

import copy
import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolButton,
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
from mu_mix.gui.playlist_panel import PlaylistPanel
from mu_mix.gui.preset_combo import PresetCombo
from mu_mix.gui.start_overlay import StartOverlay
from mu_mix.gui.transport_bar import TransportBar, format_time
from mu_mix.gui.waveform import WaveformView
from mu_mix.gui.workers import (
    GpuStatus,
    LoadedTrack,
    SeparatorFactory,
    Worker,
    batch_worker,
    demucs_factory,
    export_worker,
    gpu_worker,
    load_worker,
    separation_worker,
)
from mu_mix.presets import apply_preset, get_preset, match_preset
from mu_mix.project import MAX_REGIONS, ProjectSettings, Region, load_project, save_project
from mu_mix.separation.base import STEM_LABELS_JA, STEM_NAMES, SeparationMode
from mu_mix.stems import default_output_root, find_existing, safe_name, song_dir

UI_FPS = 30
SEEK_STEP_SEC = 5.0
SAVE_DELAY_MS = 1000
END_MARGIN_SEC = 0.5  # これより末尾に近い保存位置は復元しない（最後まで聴いた曲は頭から）
CLOSE_WAIT_MS = 5000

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


GPU_HELP_URL = "https://github.com/YukiShima1010/mu-mix/blob/main/docs/source/windows.md"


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
        self._header: tuple[str, str] | None = None  # 開いている曲の見出し（曲名・情報）
        self._dialogs = 0  # 確認の画面を出している数
        self.gpu = GpuStatus()
        self.regions: list[Region] = []  # M-15: 今の曲の保存した区間
        self._autoplay = False  # 開き終わったら再生する（次の曲へ進むとき）
        self._from_start = False
        self._was_playing = False
        # PL-04: まとめて分離
        self.batch_queue: list[Path] = []
        self.batch_mode: SeparationMode | None = None
        self.batch_worker: Worker | None = None
        self.batch_current: Path | None = None
        self._retired: list[Worker] = []
        self.gpu_probe: Worker | None = None

        self.setWindowTitle("mu-mix")
        self.setMinimumSize(1000, 600)  # U-05
        self.resize(1180, 720)
        self.setAcceptDrops(True)  # F-02
        self._build()
        self._connect()
        self._set_loaded(False)
        self._restore_app_state()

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
        preset_label = QLabel("プリセット")
        preset_label.setObjectName("sub")
        self.preset_combo = PresetCombo()  # M-16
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
        self.open_btn = QToolButton()
        self.open_btn.setText("開く")
        self.open_btn.setToolTip("曲を開く（▾ で最近開いた曲）")
        self.open_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.recent_menu = QMenu(self.open_btn)
        self.recent_menu.aboutToShow.connect(self._rebuild_recent_menu)
        self.open_btn.setMenu(self.recent_menu)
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
        header.addWidget(preset_label)
        header.addWidget(self.preset_combo)
        header.addSpacing(12)
        header.addWidget(mode_label)
        header.addWidget(self.mode_combo)
        header.addSpacing(8)
        header.addWidget(self.export_btn)
        header.addWidget(self.open_btn)
        root.addLayout(header)

        # 左: 再生エリア / 右: プレイリスト（U-07）
        player = QWidget()
        left = QVBoxLayout(player)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(10)
        self.waveform = WaveformView()
        left.addWidget(self.waveform)
        self.transport = TransportBar()
        self.reset_btn = self.transport.reset_btn
        self.region_menu = QMenu(self.transport.region_btn)
        self.region_menu.aboutToShow.connect(self._rebuild_region_menu)
        self.transport.region_btn.setMenu(self.region_menu)
        left.addWidget(self.transport)

        self.stack = QStackedWidget()
        hint = QLabel(
            "曲をここにドラッグ＆ドロップするか、［開く］を押してください\n\n"
            "WAV / MP3 / FLAC / M4A / AIFF（15 分まで）"
        )
        hint.setObjectName("hint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint_frame = QFrame()
        hint_frame.setObjectName("panel")
        QVBoxLayout(hint_frame).addWidget(hint)
        self.stack.addWidget(hint_frame)

        # 曲を開いたあと: ミキサー（開いているとき）/ パートの消音ボタン（閉じているとき）
        self.mix_stack = QStackedWidget()
        self.mix_stack.addWidget(self._build_quick_parts())
        mixer = QWidget()
        mix_lay = QHBoxLayout(mixer)
        mix_lay.setContentsMargins(0, 0, 0, 0)
        mix_lay.setSpacing(6)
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
        self.mix_stack.addWidget(mixer)
        self.stack.addWidget(self.mix_stack)
        left.addWidget(self.stack, stretch=1)

        self.playlist = PlaylistPanel()
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(player)
        self.splitter.addWidget(self.playlist)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([900, 250])
        root.addWidget(self.splitter, stretch=1)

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

    def _build_quick_parts(self) -> QWidget:
        """ミキサーを閉じているときの、パートごとの消音ボタン（M ボタンと連動）。"""
        frame = QFrame()
        frame.setObjectName("panel")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(16, 14, 16, 14)
        title = QLabel("パートの消音（押すと ON / OFF。細かい音量は［ミックス］で調整）")
        title.setObjectName("sub")
        lay.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.quick_mutes: dict[str, QPushButton] = {}
        for name in STEM_NAMES:
            color = theme.STEM_COLORS[name]
            b = QPushButton()
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setMinimumHeight(64)
            b.setStyleSheet(
                f"QPushButton {{ border: 2px solid {color}; color: {color}; font-size: 15px;"
                f" font-weight: 700; border-radius: 10px; background: {theme.PANEL}; }}"
                f"QPushButton:checked {{ border-color: {theme.BORDER}; color: {theme.SUBTEXT};"
                f" background: {theme.BG}; }}"
            )
            b.toggled.connect(lambda on, n=name: self._on_quick_mute(n, on))
            self.quick_mutes[name] = b
            row.addWidget(b)
            self._label_quick(name)
        lay.addLayout(row)
        lay.addStretch()
        return frame

    def _label_quick(self, name: str) -> None:
        b = self.quick_mutes[name]
        b.setText(f"{STEM_LABELS_JA[name]}\n{'消音中' if b.isChecked() else 'ON'}")

    def _on_quick_mute(self, name: str, on: bool) -> None:
        self._label_quick(name)
        mute = self.strips[name].mute
        if mute.isChecked() != on:
            mute.setChecked(on)  # → _on_mute

    def _sync_quick(self, name: str, on: bool) -> None:
        b = self.quick_mutes[name]
        b.blockSignals(True)
        b.setChecked(on)
        b.blockSignals(False)
        self._label_quick(name)

    def _connect(self) -> None:
        self.open_btn.clicked.connect(self.choose_file)
        self.cache_btn.clicked.connect(self.manage_cache)
        self.log_btn.clicked.connect(self.show_log)
        self.export_btn.clicked.connect(self.export)
        self.reset_btn.clicked.connect(self.reset_settings)
        self.job_row.cancel.clicked.connect(self.cancel_job)
        self.bg_row.cancel.clicked.connect(self.cancel_background)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.preset_combo.presetChosen.connect(self.apply_preset)

        t = self.transport
        t.playToggled.connect(self.toggle_play)
        t.stopRequested.connect(self.stop)
        t.setARequested.connect(lambda: self._set_loop_point(0))
        t.setBRequested.connect(lambda: self._set_loop_point(1))
        t.loopToggled.connect(self.set_loop_enabled)
        t.speedChanged.connect(self._on_speed)
        t.semitonesChanged.connect(self._on_semitones)
        t.loopGapChanged.connect(self._on_loop_gap)
        t.mixToggled.connect(self.set_mix_open)

        pl = self.playlist
        pl.openRequested.connect(lambda path: self.play_path(path, autoplay=True))
        pl.addRequested.connect(self.choose_playlist_files)
        pl.changed.connect(self._on_playlist_changed)
        pl.batchToggled.connect(self.toggle_batch)
        pl.prevRequested.connect(lambda: self.skip(-1))
        pl.nextRequested.connect(lambda: self.skip(1))
        pl.repeatChanged.connect(lambda mode: prefs.set_value("repeat", mode))

        self.waveform.seekRequested.connect(self.seek)
        self.waveform.loopSelected.connect(self._on_loop_selected)
        self.waveform.loopCleared.connect(lambda: self.set_loop(None))

        for strip in [*self.strips.values(), self.master_strip]:
            strip.gainChanged.connect(self._on_gain)
            strip.muteToggled.connect(self._on_mute)
            if strip.stem != "master":
                strip.muteToggled.connect(self._sync_quick)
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

    def open_file(self, path: Path, autoplay: bool = False, from_start: bool = False) -> None:
        self.start_screen.dismiss()
        path = Path(path).absolute()  # 相対パスのままだと、次の起動で見つからなくなる
        if self._busy() and path == self._opening:  # いま開いている最中の曲
            self._autoplay = self._autoplay or autoplay
            return
        # 開けないファイルなら、実行中の処理は止めない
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
        if self._busy():
            with self._dialog():
                ans = QMessageBox.question(
                    self, "mu-mix", "実行中の処理をキャンセルして、新しい曲を開きますか？"
                )
            if ans != QMessageBox.StandardButton.Yes:
                return
            self._retire(self.worker)
            self.job_row.stop("キャンセルしました")
        log.info("曲を開く: %s", path.name)
        prefs.add_recent(path)
        self.playlist.add_paths([path])
        self.playlist.set_current(path)
        self._take_from_batch(path)
        # 前の曲の設定を保存し、裏の処理（高速版はもう使えている）は確認なしで止める
        self.save_settings()
        self._drop_background()
        self._opening = path
        self._autoplay, self._from_start = autoplay, from_start
        self._show_header(
            (
                path.stem,
                f"{format_time(info.duration_sec)}  ·  {info.samplerate / 1000:g} kHz"
                f"  ·  {info.channels}ch",
            )
        )
        self._open_with_choice(path, self.current_choice())

    def _show_header(self, header: tuple[str, str] | None) -> None:
        title, info = header or ("曲が開かれていません", "")
        self.title_label.setText(title)
        self.info_label.setText(info)

    def _abort_opening(self) -> None:
        """開くのに失敗・中止したら、見出しと印を、鳴らせる状態の曲に戻す。"""
        if self._opening is None:
            return
        self._opening = None
        self._show_header(self._header)
        self.playlist.set_current(self.track.source if self.track else None)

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
            self._pause_batch()  # 同時に 2 曲を分離しない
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
        self._after_job()

    def _after_job(self) -> None:
        self._refresh_statuses()
        QTimer.singleShot(0, self._pump_batch)

    def cancel_job(self) -> None:
        if self.worker is not None and self.worker.is_running():
            self.worker.cancel()
            self.job_row.label.setText("キャンセルしています…（区切りのよいところで止まります）")
            self.job_row.cancel.setEnabled(False)

    def _on_failed(self, message: str) -> None:
        self.job_row.stop("エラーが発生しました")
        self._autoplay = False
        self._abort_opening()
        self._update_buttons()
        self._after_job()
        self._error(message)

    def _on_cancelled(self) -> None:
        self.job_row.stop("キャンセルしました")
        self._autoplay = False
        self._abort_opening()
        self._update_buttons()
        self._after_job()

    def _retire(self, worker: Worker | None) -> None:
        """中止して結果を捨てる。止まるまで待つと画面が固まるので待たず、

        動いている QThread を破棄すると落ちるので、止まるまで参照を残す。
        """
        self._retired = [w for w in self._retired if w.is_running()]
        if worker is not None:
            worker.events.blockSignals(True)
            worker.cancel()
            self._retired.append(worker)

    # ---- 読み込み完了 ----
    def _on_loaded(self, track: LoadedTrack) -> None:
        """新しい Player を作ってミキサーを表示し、保存された設定を復元する。"""
        self.save_settings()  # 読み込み中に前の曲で操作した分
        self._opening = None
        self._header = (self.title_label.text(), self.info_label.text())
        if self.player is not None:
            self.player.close()
        self.track = track
        self.player = Player(track.stems, track.samplerate, stream_factory=self.stream_factory)
        for strip in [*self.strips.values(), self.master_strip]:
            strip.reset()
        for name in self.strips:
            self._sync_quick(name, False)
        self.transport.reset()
        self.loop, self.loop_enabled = None, False
        self.regions = []
        self.player.set_loop_gap(*self.transport.loop_gap())
        self.waveform.set_track(track.peaks, self.player.duration_sec)
        self._set_loaded(True)
        mode = track.stem_set.mode.label_ja
        msg = f"保存済みの{mode}版を使っています" if track.reused else f"{mode}モードで分離しました"
        restored = self.restore_settings()
        self._update_preset_ui()
        if restored:
            msg += "。前回の設定を復元しました"
        self.job_row.stop(f"{msg}（保存先: {track.stem_set.directory}）")
        self.setWindowTitle(f"{track.source.stem} — mu-mix")
        self.playlist.set_current(track.source)
        if self._autoplay:
            self._autoplay = False
            if self._from_start:
                self.seek(0)
            self.toggle_play()

    def _on_loaded_then_hq(self, track: LoadedTrack) -> None:
        """段階モード: 高速版で使い始め、裏で高品質版を作る。"""
        self._on_loaded(track)
        self.start_background_hq()

    # ================= 段階モード: 裏の高品質分離 =================
    def start_background_hq(self) -> None:
        if self.track is None or self.track.stem_set.mode == SeparationMode.HQ:
            return
        source = self.track.source
        self._pause_batch()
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

    def _background_running(self) -> bool:
        return self.bg_worker is not None and self.bg_worker.is_running()

    def cancel_background(self) -> None:
        """［キャンセル］ボタン。止まったら、中止したことを表示する。"""
        if self._background_running():
            self.bg_worker.cancel()
            self.bg_row.cancel.setEnabled(False)

    def _drop_background(self) -> None:
        """曲やモードを切り替えるとき: 中止して表示も消す。"""
        if self.bg_worker is None:
            return
        self._retire(self.bg_worker)
        self.bg_worker = None
        self.bg_row.stop()
        self.bg_row.setVisible(False)
        QTimer.singleShot(0, self._pump_batch)

    def _on_background_done(self, track: LoadedTrack) -> None:
        if self.track is None or self.player is None or track.source != self.track.source:
            self._on_background_end("")
            return
        self.swap_stems(track)
        self._on_background_end("高品質版に切り替えました")

    def _on_background_end(self, message: str) -> None:
        self.bg_row.stop(message)
        self.bg_row.setVisible(bool(message))
        self._after_job()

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
        making_hq = self._background_running() and not self.bg_worker.job.cancel_event.is_set()
        if want == SeparationMode.HQ and making_hq:
            return  # 裏で作成中の高品質版を、そのまま待つ
        if self.track.stem_set.mode == want:
            if want == SeparationMode.FAST:
                self._drop_background()  # 高速を選んだら、高品質版に切り替えない
            return
        source = self.track.source
        if choice != STAGED and find_existing(self.output_root, source, want) is None:
            with self._dialog():
                ans = QMessageBox.question(
                    self,
                    "mu-mix",
                    f"この曲の{want.label_ja}版はまだありません。"
                    f"{want.label_ja}モードで分離しますか？",
                )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._drop_background()
        if choice == STAGED and find_existing(self.output_root, source, want) is None:
            self.start_background_hq()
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
        if self.batch_current is not None:
            sources.append(self.batch_current)
        return {song_dir(self.output_root, s).name for s in sources}

    def manage_cache(self) -> None:
        with self._dialog():
            dialog = CacheDialog(self.output_root, self.songs_in_use(), self)
            dialog.exec()
            dialog.deleteLater()
        self._refresh_statuses()

    def show_log(self) -> None:
        dialog = LogDialog(self)
        dialog.exec()
        dialog.deleteLater()

    # ================= アプリの状態（M6） =================
    def _restore_app_state(self) -> None:
        self.playlist.set_paths(prefs.playlist())
        self.playlist.set_repeat(prefs.get("repeat", "off"))
        gap = prefs.get("loop_gap", [0, False])
        if isinstance(gap, list) and len(gap) == 2:
            self.transport.set_loop_gap(float(gap[0] or 0), bool(gap[1]))
        self.set_mix_open(bool(prefs.get("mixer_open", True)), save=False)
        self._refresh_statuses()

    def set_mix_open(self, on: bool, save: bool = True) -> None:
        """U-07: ミキサーの開閉。"""
        self.mix_stack.setCurrentIndex(1 if on else 0)
        self.transport.set_mix_open(on)
        if save:
            prefs.set_value("mixer_open", on)

    # ================= 最近の曲（P-02） =================
    def _rebuild_recent_menu(self) -> None:
        menu = self.recent_menu
        menu.clear()
        items = prefs.recent()
        if not items:
            menu.addAction("最近開いた曲はありません").setEnabled(False)
        for path in items:
            action = menu.addAction(path.stem)
            action.setToolTip(str(path))
            action.setEnabled(path.exists())
            action.triggered.connect(lambda _=False, p=path: self.open_file(p))

    # ================= 区間の保存（M-15） =================
    def _rebuild_region_menu(self) -> None:
        menu = self.region_menu
        menu.clear()
        if not self.regions:
            menu.addAction("保存した区間はありません").setEnabled(False)
        for region in self.regions:
            text = f"{region.name}　{format_time(region.a)} 〜 {format_time(region.b)}"
            menu.addAction(text).triggered.connect(lambda _=False, r=region: self.apply_region(r))
        menu.addSeparator()
        save = menu.addAction("今の区間を保存")
        save.setEnabled(self.loop is not None)
        save.triggered.connect(self.save_region)
        if self.regions:
            delete = menu.addMenu("削除")
            for region in self.regions:
                delete.addAction(region.name).triggered.connect(
                    lambda _=False, r=region: self.delete_region(r)
                )

    def apply_region(self, region: Region) -> None:
        if self.player is None:
            return
        self.set_loop((region.a, region.b), enable=True)
        self.seek(region.a)

    def ask_region_name(self, default: str) -> str | None:
        name, ok = QInputDialog.getText(
            self, "区間を保存", "区間の名前（例: サビ、ソロ）", text=default
        )
        return name.strip() if ok and name.strip() else None

    def save_region(self) -> None:
        loop = self.loop
        if loop is None:
            return
        with self._dialog():
            name = self.ask_region_name(f"区間 {len(self.regions) + 1}")
        if name is None:
            return
        region = Region(name[:40], *loop)
        others = [r for r in self.regions if r.name != region.name]
        if len(others) >= MAX_REGIONS:
            self._error(f"保存できる区間は {MAX_REGIONS} 個までです。")
            return
        self.regions = [*others, region]
        self.schedule_save()
        self.job_row.label.setText(f"区間「{region.name}」を保存しました")

    def delete_region(self, region: Region) -> None:
        self.regions = [r for r in self.regions if r != region]
        self.schedule_save()

    # ================= プレイリスト（PL-01〜PL-05） =================
    def choose_playlist_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
        paths, _ = QFileDialog.getOpenFileNames(
            self, "プレイリストに追加", str(Path.home()), f"音声ファイル ({exts})"
        )
        self.playlist.add_paths([Path(p) for p in paths])

    def _on_playlist_changed(self) -> None:
        paths = self.playlist.paths()
        prefs.set_playlist(paths)
        if self.batch_queue:  # リストから外した曲は、まとめて分離もしない
            self.batch_queue = [p for p in self.batch_queue if p in paths]
            if not self.batch_queue and self.batch_worker is None:
                self.playlist.set_batch_running(False)
        self._refresh_statuses()

    def play_path(self, path: Path, autoplay: bool, from_start: bool = False) -> None:
        opening_another = self._busy() and self._opening is not None
        if self.track is not None and path == self.track.source and not opening_another:
            if from_start:
                self.seek(0)
            if autoplay and not self.player.playing:
                self.toggle_play()
            return
        self.open_file(path, autoplay=autoplay, from_start=from_start)

    def skip(self, step: int) -> None:
        """前の曲 / 次の曲。再生中なら次の曲も再生する。"""
        current = self.track.source if self.track else None
        if self._busy() and self._opening is not None:
            current = self._opening  # 開いている最中の曲を基準にする
        target = self._neighbor(current, step, wrap=True)
        if target is not None:
            playing = self.player is not None and self.player.playing
            self.play_path(target, autoplay=playing, from_start=True)

    def _neighbor(self, path: Path | None, step: int, wrap: bool) -> Path | None:
        """見つからないファイルを飛ばした、前後の曲。"""
        candidate = path
        for _ in range(len(self.playlist.paths())):
            candidate = self.playlist.neighbor(candidate, step, wrap)
            if candidate is None or candidate == path:
                return candidate
            if candidate.exists():
                return candidate
        return None

    def on_track_end(self) -> None:
        """PL-03: 曲の終わり。リピートの設定に従う。"""
        # 確認の画面を出している間は進まない（対象の曲が入れ替わらないように）
        if self.track is None or self.loop_enabled or self._dialogs:
            return
        mode = self.playlist.repeat()
        current = self.track.source
        target = current if mode == "one" else self._neighbor(current, 1, wrap=mode == "all")
        if target is None:
            return
        # 書き出し・別の曲の読み込み中は、その処理を優先して止まる
        if self._busy() and (target != current or self._opening is not None):
            return
        log.info("曲の終わり（リピート: %s）→ %s", mode, target.name)
        self.play_path(target, autoplay=True, from_start=True)

    def _status_text(self, path: Path) -> str:
        if path in self.batch_queue:
            return "待ち"
        if not path.exists():
            return "見つかりません"
        if find_existing(self.output_root, path, SeparationMode.HQ) is not None:
            return "高品質"
        if find_existing(self.output_root, path, SeparationMode.FAST) is not None:
            return "高速"
        return "未分離"

    def _refresh_statuses(self) -> None:
        for path in self.playlist.paths():
            if path != self.batch_current:
                self.playlist.set_status(path, self._status_text(path))

    # ---- まとめて分離（PL-04） ----
    def batch_running(self) -> bool:
        return bool(self.batch_queue) or self.batch_worker is not None

    def toggle_batch(self) -> None:
        if self.batch_running():
            self.stop_batch()
            return
        choice = self.current_choice()
        mode = SeparationMode.HQ if choice == STAGED else choice
        queue = [
            p
            for p in self.playlist.paths()
            if p.exists() and find_existing(self.output_root, p, mode) is None
        ]
        if not queue:
            self.job_row.label.setText(f"{mode.label_ja}版を作っていない曲はありません")
            return
        log.info("まとめて分離を開始: %d 曲（%s）", len(queue), mode.label_ja)
        self.batch_mode = mode
        self.batch_queue = queue
        self.playlist.set_batch_running(True)
        self._refresh_statuses()
        self._pump_batch()

    def stop_batch(self) -> None:
        self.batch_queue.clear()
        if self.batch_worker is not None:
            self.batch_worker.cancel()
        else:
            self.playlist.set_batch_running(False)
        self._refresh_statuses()

    def _separating(self) -> bool:
        bg = self.bg_worker is not None and self.bg_worker.is_running()
        return self._busy() or bg

    def _pump_batch(self) -> None:
        """次の曲を分離する。前面の分離・段階モードの高品質化があるときは待つ。"""
        if self.batch_worker is not None or self._separating():
            return
        path = None
        while self.batch_queue:
            candidate = self.batch_queue.pop(0)
            if (
                candidate.exists()
                and find_existing(self.output_root, candidate, self.batch_mode) is None
            ):
                path = candidate
                break
        if path is None:
            if self.playlist.batch_btn.text() == "中止":
                self.playlist.set_batch_running(False)
                self._refresh_statuses()
                log.info("まとめて分離が終わりました")
            return
        worker = batch_worker(path, self.batch_mode, self.output_root, self.separator_factory)
        self.batch_worker, self.batch_current = worker, path
        self.playlist.set_status(path, "分離中 0%")
        events = worker.events
        events.progress.connect(lambda v: self.playlist.set_status(path, f"分離中 {v * 100:.0f}%"))
        events.finished.connect(lambda _: self._on_batch_end(path))
        events.failed.connect(lambda m: self._on_batch_end(path, f"分離できませんでした: {m}"))
        events.cancelled.connect(lambda: self._on_batch_end(path))
        worker.start()

    def _on_batch_end(self, path: Path, error: str | None = None) -> None:
        # スレッドが止まりきる前に QThread を消すと落ちるので、止まるまで参照を残す
        self._retired = [w for w in self._retired if w.is_running()]
        if self.batch_worker is not None:
            self._retired.append(self.batch_worker)
        self.batch_worker, self.batch_current = None, None
        if error:
            log.error("まとめて分離 %s: %s", path.name, error)
        self._refresh_statuses()
        if error:
            self.playlist.set_status(path, "失敗")
        if not self.batch_queue:
            self.playlist.set_batch_running(False)
        QTimer.singleShot(0, self._pump_batch)

    def _pause_batch(self) -> None:
        """前面の分離を始める前に、まとめて分離中の曲を止めて列の先頭に戻す。"""
        if self.batch_worker is None or self.batch_current is None:
            return
        self.batch_queue.insert(0, self.batch_current)
        self._drop_batch_worker()

    def _take_from_batch(self, path: Path) -> None:
        """まとめて分離の対象から外す（その曲は前面で処理する）。"""
        if path in self.batch_queue:
            self.batch_queue.remove(path)
        if self.batch_current == path:
            self._drop_batch_worker()

    def _drop_batch_worker(self) -> None:
        self._retire(self.batch_worker)
        self.batch_worker, self.batch_current = None, None
        self._refresh_statuses()
        QTimer.singleShot(0, self._pump_batch)

    # ================= 書き出し（X-01〜X-04） =================
    def export(self) -> None:
        if self.track is None or self.player is None or self._busy():
            return
        with self._dialog():
            opts = self.ask_export_options()
            path = self.ask_export_path() if opts is not None else None
        if path is None:
            return
        speed = self.ui_speed() if opts.apply_speed else 1.0
        semitones = self.transport.semitones() if opts.apply_key else 0
        region = self.loop if (opts.region_only and self.loop) else None
        worker = export_worker(
            path,
            self.track.stems,
            self.track.samplerate,
            copy.deepcopy(self.player.state),
            speed,
            region,
            semitones,
        )
        self._run(worker, f"書き出し中… {path.name}", True, self._on_exported)

    def ask_export_options(self) -> ExportOptions | None:
        dlg = ExportDialog(
            self.ui_speed(), self.loop, self.loop_enabled, self, self.transport.semitones()
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return dlg.options()

    def ask_export_path(self) -> Path | None:
        default_dir = song_dir(self.output_root, self.track.source)
        default = default_dir / f"{safe_name(self.track.source.stem)}_mix.wav"
        filters = "WAV（高音質）(*.wav);;MP3 (*.mp3);;FLAC（可逆圧縮）(*.flac)"
        path, selected = QFileDialog.getSaveFileName(self, "書き出し", str(default), filters)
        if not path:
            return None
        chosen = p = Path(path)
        ext = ".mp3" if "mp3" in selected else ".flac" if "flac" in selected else ".wav"
        if p.suffix.lower() not in FORMATS:
            p = p.with_name(p.name + ext)
        elif p.suffix.lower() == ".wav" and ext != ".wav":
            p = p.with_suffix(ext)  # 形式だけ切り替えて、既定の .wav が残った場合
        # 名前を変えたときは、保存の画面の上書き確認を通っていない
        if p != chosen and p.exists() and not self.confirm_overwrite(p):
            return None
        return p

    def confirm_overwrite(self, path: Path) -> bool:
        ans = QMessageBox.question(
            self, "mu-mix", f"{path.name} はすでにあります。上書きしますか？"
        )
        return ans == QMessageBox.StandardButton.Yes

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
            semitones=self.transport.semitones(),
            regions=list(self.regions),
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
            for name in self.strips:
                self._sync_quick(name, s.mixer.mutes[name])
            self._update_preset_ui()
            self.transport.speed_slider.setValue(round(s.speed * 20))
            self.player.set_speed(s.speed)
            self.transport.set_semitones(s.semitones)
            self.player.set_semitones(s.semitones)
            self.regions = list(s.regions)
            if s.loop is not None and s.loop[1] <= self.player.duration_sec + 0.01:
                self.set_loop(s.loop, enable=s.loop_enabled)
            else:
                self.set_loop(None)
            if 0 < s.position_sec < self.player.duration_sec - END_MARGIN_SEC:
                self.seek(s.position_sec)
        finally:
            self._restoring = False

    def reset_settings(self) -> None:
        if self.player is None:
            return
        # 保存した区間（M-15）はリセットしない
        self.apply_settings(ProjectSettings(mixer=MixerState(), regions=self.regions))
        self.seek(self.player.position_sec)
        self.schedule_save()
        self.job_row.label.setText("設定をリセットしました")

    # ================= モードプリセット（M-16） =================
    def apply_preset(self, key: str) -> None:
        """6 パートの音量・ミュートをプリセットどおりにする（マスターはそのまま）。"""
        if self.player is None:
            self._update_preset_ui()
            return
        preset = get_preset(key)
        state = apply_preset(self.player.state, preset)
        for name, strip in self.strips.items():
            db, mute = state.gains_db[name], state.mutes[name]
            self.player.set_gain_db(name, db)
            self.player.set_mute(name, mute)
            self.player.set_solo(name, False)
            strip.set_state(db, mute, False)
            self._sync_quick(name, mute)
        self.schedule_save()
        self._update_preset_ui(state)
        log.info("プリセット: %s", preset.label)
        self.job_row.label.setText(
            f"プリセット「{preset.label}」にしました: {preset.tip.splitlines()[0]}"
        )

    def _update_preset_ui(self, state: MixerState | None = None) -> None:
        if state is None:
            state = self.player.state if self.player is not None else None
        self.preset_combo.set_current(match_preset(state) if state is not None else None)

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
            self._update_preset_ui()

    def _on_mute(self, stem: str, on: bool) -> None:
        if self.player is not None:
            self.player.set_mute(stem, on)
            self.schedule_save()
            self._update_preset_ui()

    def _on_solo(self, stem: str, on: bool) -> None:
        if self.player is not None:
            self.player.set_solo(stem, on)
            self.schedule_save()
            self._update_preset_ui()

    def _on_speed(self, speed: float) -> None:
        if self.player is not None:
            self.player.set_speed(speed)
            self.schedule_save()

    def _on_semitones(self, semitones: int) -> None:
        if self.player is not None:
            self.player.set_semitones(semitones)
            self.schedule_save()

    def _on_loop_gap(self, seconds: float, click: bool) -> None:
        prefs.set_value("loop_gap", [seconds, click])
        if self.player is not None:
            self.player.set_loop_gap(seconds, click)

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
        playing = self.player.playing
        self.transport.set_playing(playing)
        levels = self.player.levels() if playing else {}
        for name, strip in self.strips.items():
            strip.fader.set_level(levels.get(name, 0.0))
        self.master_strip.fader.set_level(levels.get("master", 0.0))
        if self._was_playing and not playing and self.player.renderer.finished:
            self._was_playing = False
            self.on_track_end()
        self._was_playing = playing

    # ================= 補助 =================
    def _busy(self) -> bool:
        return self.worker is not None and self.worker.is_running()

    def _set_loaded(self, loaded: bool) -> None:
        self.stack.setCurrentIndex(1 if loaded else 0)
        self.transport.setEnabled(loaded)
        self.waveform.setEnabled(loaded)
        self.preset_combo.setEnabled(loaded)
        self._update_buttons()

    def _update_buttons(self) -> None:
        loaded = self.track is not None
        self.export_btn.setEnabled(loaded and not self._busy())
        self.reset_btn.setEnabled(loaded)

    @contextmanager
    def _dialog(self) -> Iterator[None]:
        self._dialogs += 1
        try:
            yield
        finally:
            self._dialogs -= 1

    def _error(self, message: str) -> None:
        log.error("画面に表示したエラー: %s", message)
        with self._dialog():
            QMessageBox.warning(self, "mu-mix", message)

    # ================= ドラッグ＆ドロップ（F-02） =================
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if len(paths) == 1:
            self.open_file(paths[0])
            return
        # 複数なら、対応形式だけプレイリストに足す（PL-01）。何も開いていなければ最初の曲を開く
        songs = [p for p in paths if p.suffix.lower() in SUPPORTED_EXTENSIONS]
        self.playlist.add_paths(songs)
        if songs and self.track is None and not self._busy():
            self.open_file(songs[0])

    def _running_workers(self) -> list[Worker]:
        workers = (self.worker, self.bg_worker, self.gpu_probe, self.batch_worker, *self._retired)
        return [w for w in workers if w is not None and w.is_running()]

    def has_running_workers(self) -> bool:
        """終了時に、中止しきれなかった処理が残っているか（app.py が使う）。"""
        return bool(self._running_workers())

    def closeEvent(self, e) -> None:  # noqa: N802
        self.save_settings()
        self.batch_queue.clear()
        running = self._running_workers()
        if running:
            self.hide()  # 中止を待つ間に、固まった画面を見せない
            for w in running:
                w.events.blockSignals(True)
                w.cancel()
            deadline = time.monotonic() + CLOSE_WAIT_MS / 1000
            for w in running:
                w.wait(max(0, int((deadline - time.monotonic()) * 1000)))
        if self.player is not None:
            self.player.close()
        super().closeEvent(e)
