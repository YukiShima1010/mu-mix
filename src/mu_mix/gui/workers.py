"""重い処理（分離・ステム読み込み・波形計算）を GUI の外で行うワーカー（S-06）。

QThread 上で動き、結果と進捗は Qt シグナルでメインスレッドへ渡す。
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QThread, Signal

from mu_mix import gpu_hardware, prefs
from mu_mix.audio.export import ExportError, export_mix
from mu_mix.audio.io import AudioLoadError
from mu_mix.audio.mixer import MixerState, load_stems
from mu_mix.audio.renderer import RenderCancelled
from mu_mix.gui.waveform import compute_peaks
from mu_mix.separation.base import SeparationCancelled, SeparationMode, Separator
from mu_mix.stems import StemSet

# (モデル名, 分離エンジン) を作る関数。torch の import を遅らせるため関数で渡す。
# background=True のときは、再生を邪魔しないよう CPU を控えめに使うエンジンを返す。
SeparatorFactory = Callable[..., tuple[str, Separator]]


def background_threads() -> int:
    """裏で分離するときの torch のスレッド数: コア数 − 2（最低 1）。"""
    return max(1, (os.cpu_count() or 4) - 2)


def demucs_factory(background: bool = False) -> tuple[str, Separator]:
    from mu_mix.separation.demucs_engine import DEFAULT_MODEL, DemucsSeparator, resolve_device

    threads = background_threads() if background else None
    device = resolve_device(prefs.device_choice())
    return DEFAULT_MODEL, DemucsSeparator(DEFAULT_MODEL, device=device, threads=threads)


@dataclass(frozen=True)
class GpuStatus:
    kind: str | None = None  # "mps" / "cuda" / "xpu"。使えなければ None
    name: str = ""
    unusable: str | None = None  # 載っているのに、今の版では使えない GPU の名前


def probe_gpu() -> GpuStatus:
    """使える GPU を調べる（torch の読み込みに時間がかかるのでワーカーで呼ぶ）。"""
    from mu_mix.separation.demucs_engine import available_gpu

    gpu = available_gpu()
    if gpu is not None:
        return GpuStatus(*gpu)
    return GpuStatus(unusable=gpu_hardware.accelerator_name())


def gpu_worker(probe: Callable[[], GpuStatus] = probe_gpu) -> Worker:
    return Worker(lambda job: probe())


@dataclass
class LoadedTrack:
    source: Path
    stem_set: StemSet
    stems: np.ndarray  # float32[6, 2, N]
    samplerate: int
    peaks: np.ndarray
    reused: bool


log = logging.getLogger(__name__)


class _Job(QObject):
    progress = Signal(float)
    stage = Signal(str)
    finished = Signal(object)  # LoadedTrack / 書き出したファイルの Path
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn: Callable[[_Job], object]) -> None:
        super().__init__()
        self._fn = fn
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            self.finished.emit(self._fn(self))
        except (SeparationCancelled, RenderCancelled):
            log.info("キャンセルしました")
            self.cancelled.emit()
        except (AudioLoadError, ExportError, ValueError, OSError) as e:
            log.error("%s", e, exc_info=True)
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001 予期しないエラーも画面に出す
            log.exception("予期しないエラー")
            self.failed.emit(f"予期しないエラーが発生しました: {e}")


class _Events(QObject):
    """メインスレッドに置く中継役。

    ワーカーのシグナルを一度ここで受けてから出し直すので、ここに接続したラムダや関数は
    必ずメインスレッドで呼ばれる（ラムダを直接ワーカーのシグナルにつなぐと、
    ワーカースレッドで実行されてしまうため）。
    """

    progress = Signal(float)
    stage = Signal(str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()


class Worker:
    """QThread と _Job の組。``start()`` 後は ``events`` のシグナルで結果を受け取る。

    メインスレッドで作ること。
    """

    def __init__(self, fn: Callable[[_Job], object]) -> None:
        self.thread = QThread()
        self.job = _Job(fn)
        self.job.moveToThread(self.thread)
        self.events = _Events()  # メインスレッドに残る
        # 結果を受け取る側より先につなぐ。受け取った時点で is_running() が False になるように、
        # スレッドが止まりきるのを待つ（quit 済みなので一瞬）
        thread = self.thread
        for sig in (self.events.finished, self.events.failed, self.events.cancelled):
            sig.connect(lambda *_: thread.wait())
        self.thread.started.connect(self.job.run)
        # quit はワーカースレッド側で直接呼ぶ（メインスレッドが wait() 中でも止まれるように）
        for sig in (self.job.finished, self.job.failed, self.job.cancelled):
            sig.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        for name in ("progress", "stage", "finished", "failed", "cancelled"):
            getattr(self.job, name).connect(
                getattr(self.events, name), Qt.ConnectionType.QueuedConnection
            )

    def start(self) -> None:
        self.thread.start()

    def cancel(self) -> None:
        self.job.cancel_event.set()

    def wait(self, ms: int = 10000) -> bool:
        return self.thread.wait(ms)

    def is_running(self) -> bool:
        return self.thread.isRunning()


def _check_cancel(job: _Job) -> None:
    if job.cancel_event.is_set():
        raise SeparationCancelled()


def _load(job: _Job, source: Path, stem_set: StemSet, reused: bool) -> LoadedTrack:
    _check_cancel(job)
    job.stage.emit("パートを読み込み中…")
    stems, sr = load_stems(stem_set.paths)
    job.stage.emit("波形を計算中…")
    peaks = compute_peaks(stems)
    _check_cancel(job)
    return LoadedTrack(source, stem_set, stems, sr, peaks, reused)


def separation_worker(
    source: Path,
    mode: SeparationMode,
    output_root: Path,
    factory: SeparatorFactory = demucs_factory,
    background: bool = False,
) -> Worker:
    """分離（保存済みなら再利用）→ 読み込み → 波形計算。"""

    def fn(job: _Job) -> LoadedTrack:
        from mu_mix.pipeline import separate_file

        job.stage.emit("AI モデルを準備中…（初回はダウンロードします）")
        model_name, separator = factory(background=background)
        job.stage.emit(f"{mode.label_ja}モードで分離中…")
        stem_set, reused = separate_file(
            source,
            mode,
            output_root,
            separator,
            model_name,
            progress=job.progress.emit,
            cancel=job.cancel_event,
        )
        return _load(job, source, stem_set, reused)

    return Worker(fn)


def load_worker(source: Path, stem_set: StemSet) -> Worker:
    """保存済みのステムを読み込むだけ。"""
    return Worker(lambda job: _load(job, source, stem_set, True))


def export_worker(
    path: Path,
    stems: np.ndarray,
    samplerate: int,
    state: MixerState,
    speed: float,
    region_sec: tuple[float, float] | None,
    semitones: int = 0,
) -> Worker:
    """ミックスの書き出し（X-01〜X-04）。終わったら書き出したファイルの Path を返す。"""

    def fn(job: _Job) -> Path:
        job.stage.emit(f"書き出し中… {path.name}")
        return export_mix(
            path,
            stems,
            samplerate,
            state,
            speed=speed,
            region_sec=region_sec,
            progress=job.progress.emit,
            cancel=job.cancel_event,
            semitones=semitones,
        )

    return Worker(fn)


def batch_worker(
    source: Path,
    mode: SeparationMode,
    output_root: Path,
    factory: SeparatorFactory = demucs_factory,
) -> Worker:
    """まとめて分離（PL-04）: 裏用のスレッド数で分離して保存するだけ（読み込まない）。"""

    def fn(job: _Job) -> StemSet:
        from mu_mix.pipeline import separate_file

        model_name, separator = factory(background=True)
        stem_set, _ = separate_file(
            source,
            mode,
            output_root,
            separator,
            model_name,
            progress=job.progress.emit,
            cancel=job.cancel_event,
        )
        return stem_set

    return Worker(fn)
