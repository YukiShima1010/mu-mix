"""重い処理（分離・ステム読み込み・波形計算）を GUI の外で行うワーカー（S-06）。

QThread 上で動き、結果と進捗は Qt シグナルでメインスレッドへ渡す。
"""

from __future__ import annotations

import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from mu_mix.audio.io import AudioLoadError
from mu_mix.audio.mixer import load_stems
from mu_mix.gui.waveform import compute_peaks
from mu_mix.separation.base import SeparationCancelled, SeparationMode, Separator
from mu_mix.stems import StemSet

# (モデル名, 分離エンジン) を作る関数。torch の import を遅らせるため関数で渡す。
SeparatorFactory = Callable[[], tuple[str, Separator]]


def demucs_factory() -> tuple[str, Separator]:
    from mu_mix.separation.demucs_engine import DEFAULT_MODEL, DemucsSeparator

    return DEFAULT_MODEL, DemucsSeparator(DEFAULT_MODEL)


@dataclass
class LoadedTrack:
    source: Path
    stem_set: StemSet
    stems: np.ndarray  # float32[6, 2, N]
    samplerate: int
    peaks: np.ndarray
    reused: bool


class _Job(QObject):
    progress = Signal(float)
    stage = Signal(str)
    finished = Signal(object)  # LoadedTrack
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn: Callable[[_Job], LoadedTrack]) -> None:
        super().__init__()
        self._fn = fn
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            self.finished.emit(self._fn(self))
        except SeparationCancelled:
            self.cancelled.emit()
        except (AudioLoadError, ValueError, OSError) as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001 予期しないエラーも画面に出す
            traceback.print_exc()
            self.failed.emit(f"予期しないエラーが発生しました: {e}")


class Worker:
    """QThread と _Job の組。``start()`` 後はシグナルで結果を受け取る。"""

    def __init__(self, fn: Callable[[_Job], LoadedTrack]) -> None:
        self.thread = QThread()
        self.job = _Job(fn)
        self.job.moveToThread(self.thread)
        self.thread.started.connect(self.job.run)
        for sig in (self.job.finished, self.job.failed, self.job.cancelled):
            sig.connect(self.thread.quit)

    def start(self) -> None:
        self.thread.start()

    def cancel(self) -> None:
        self.job.cancel_event.set()

    def wait(self, ms: int = 10000) -> bool:
        return self.thread.wait(ms)

    def is_running(self) -> bool:
        return self.thread.isRunning()


def _load(job: _Job, source: Path, stem_set: StemSet, reused: bool) -> LoadedTrack:
    job.stage.emit("パートを読み込み中…")
    stems, sr = load_stems(stem_set.paths)
    job.stage.emit("波形を計算中…")
    peaks = compute_peaks(stems)
    return LoadedTrack(source, stem_set, stems, sr, peaks, reused)


def separation_worker(
    source: Path,
    mode: SeparationMode,
    output_root: Path,
    factory: SeparatorFactory = demucs_factory,
) -> Worker:
    """分離（保存済みなら再利用）→ 読み込み → 波形計算。"""

    def fn(job: _Job) -> LoadedTrack:
        from mu_mix.pipeline import separate_file

        job.stage.emit("AI モデルを準備中…（初回はダウンロードします）")
        model_name, separator = factory()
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
