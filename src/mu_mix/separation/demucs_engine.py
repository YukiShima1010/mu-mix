"""Demucs（htdemucs_6s）による分離エンジン（S-01〜S-04, S-09）。

- モデルは初回のみ HuggingFace Hub（adefossez/HTDemucs-6s）からダウンロードされ、
  以降は ~/.cache/huggingface のキャッシュを使う。
- デバイスは auto のとき MPS → CUDA → XPU（Intel）→ CPU の順。GPU で失敗したら CPU でやり直す。
- 曲全体は CPU メモリに置き、計算だけをデバイスで区間ごとに行う（S-09）。
"""

from __future__ import annotations

import logging
import os
import threading

import numpy as np

from mu_mix.separation.base import (
    MODE_PARAMS,
    STEM_NAMES,
    ProgressCallback,
    SeparationCancelled,
    SeparationMode,
    SeparationResult,
)

# torch の import より前に設定する必要がある。
# MPS 未対応の演算があっても、その演算だけ CPU で実行させる。
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")  # 未ログインの警告などを出さない

import torch  # noqa: E402
from demucs.apply import apply_model  # noqa: E402
from demucs.audio import convert_audio  # noqa: E402
from demucs.pretrained import get_model  # noqa: E402

log = logging.getLogger(__name__)

DEFAULT_MODEL = "htdemucs_6s"
# set_num_threads はアプリ全体に効くので、絞らない処理のために元の値を覚えておく
_DEFAULT_THREADS = torch.get_num_threads()


def pick_device(requested: str = "auto") -> str:
    """S-04: 使える中で最も速いデバイス名を返す。"""
    if requested != "auto":
        return requested
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    xpu = getattr(torch, "xpu", None)  # Intel Arc。古い PyTorch には無い
    if xpu is not None and xpu.is_available():
        return "xpu"
    return "cpu"


def available_gpu() -> tuple[str, str] | None:
    """今の PyTorch で使える GPU の (種類, 名前)。無ければ None。"""
    kind = pick_device("auto")
    if kind == "cpu":
        return None
    if kind == "mps":
        return kind, "Apple の GPU"
    backend = torch.cuda if kind == "cuda" else torch.xpu
    try:
        return kind, backend.get_device_name(0)
    except RuntimeError:
        return kind, kind.upper()


def resolve_device(choice: str | None) -> str:
    """S-10: 画面で選んだ "cpu" / "gpu" / 未回答 から、使うデバイス名を決める。"""
    if choice == "cpu":
        return "cpu"
    kind = pick_device("auto")
    # 未回答のうちは、標準で対応している Apple の GPU だけを使う
    if choice == "gpu" or kind == "mps":
        return kind
    return "cpu"


class _Progress:
    """Demucs のコールバック（区間ごとの start/end）を 0.0〜1.0 の進捗に変換する。

    1 区間が終わるたびに呼ばれる。shifts 回の分離を順に行うので、
    全体 = (完了した shift 数 + 現在の shift 内の位置) / shifts。
    """

    def __init__(
        self,
        shifts: int,
        progress: ProgressCallback | None,
        cancel: threading.Event | None,
    ) -> None:
        self.shifts = max(shifts, 1)
        self.progress = progress
        self.cancel = cancel
        self.last = 0.0

    def __call__(self, info: dict) -> None:
        if self.cancel is not None and self.cancel.is_set():
            # Demucs は KeyboardInterrupt で中断する仕様。
            raise KeyboardInterrupt
        if info.get("state") != "end" or self.progress is None:
            return
        length = max(int(info.get("audio_length", 1)), 1)
        within = min(int(info.get("segment_offset", 0)) / length, 1.0)
        models = max(int(info.get("models", 1)), 1)
        done_passes = info.get("model_idx_in_bag", 0) * self.shifts + info.get("shift_idx", 0)
        value = (done_passes + within) / (models * self.shifts)
        # 区間の並列処理などで逆戻りしないよう単調増加にする
        if value > self.last:
            self.last = min(value, 0.99)
            self.progress(self.last)


class DemucsSeparator:
    """`mu_mix.separation.base.Separator` の Demucs 実装。"""

    def __init__(
        self, model_name: str = DEFAULT_MODEL, device: str = "auto", threads: int | None = None
    ) -> None:
        """``threads`` を指定すると torch の CPU スレッド数を絞る（裏で処理するとき用）。"""
        self.model_name = model_name
        self.device = pick_device(device)
        self.threads = threads
        self._model = None

    def load(self) -> None:
        """モデルを読み込む（初回はダウンロード）。separate() でも自動で呼ばれる。"""
        if self._model is None:
            log.info("モデル %s を読み込み中（デバイス %s）", self.model_name, self.device)
            model = get_model(self.model_name)
            model.eval()
            missing = set(STEM_NAMES) - set(model.sources)
            if missing:
                raise ValueError(
                    f"モデル {self.model_name} は 6 パートに対応していません: {missing}"
                )
            self._model = model

    @property
    def samplerate(self) -> int:
        self.load()
        return int(self._model.samplerate)

    def separate(
        self,
        audio: np.ndarray,
        samplerate: int,
        mode: SeparationMode,
        progress: ProgressCallback | None = None,
        cancel: threading.Event | None = None,
    ) -> SeparationResult:
        self.load()
        model = self._model
        params = MODE_PARAMS[mode]
        torch.set_num_threads(_DEFAULT_THREADS if self.threads is None else max(1, self.threads))

        wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
        # モノラル→ステレオ化・リサンプリング（モデルは 44.1kHz ステレオ）
        wav = convert_audio(wav, samplerate, model.samplerate, model.audio_channels)

        # Demucs 標準の正規化（api.Separator.separate_tensor と同じ）
        ref = wav.mean(0)
        mean, std = ref.mean(), ref.std() + 1e-8
        mix = ((wav - mean) / std)[None]

        try:
            out = self._apply(model, mix, params, self.device, progress, cancel)
            device = self.device
        except KeyboardInterrupt as e:
            raise SeparationCancelled() from e
        except (RuntimeError, NotImplementedError, AssertionError) as e:
            # AssertionError: CUDA を含まない PyTorch で cuda を指定したとき
            if self.device == "cpu":
                raise
            log.warning("%s での分離に失敗したため CPU でやり直します: %s", self.device, e)
            if progress is not None:
                progress(0.0)
            try:
                out = self._apply(model, mix, params, "cpu", progress, cancel)
            except KeyboardInterrupt as e2:
                raise SeparationCancelled() from e2
            device = "cpu"

        out = (out * std + mean)[0]
        stems = {
            name: out[model.sources.index(name)].numpy().astype(np.float32, copy=False)
            for name in STEM_NAMES
        }
        if progress is not None:
            progress(1.0)
        return SeparationResult(stems=stems, samplerate=int(model.samplerate), device=device)

    @staticmethod
    def _apply(model, mix, params, device, progress, cancel) -> torch.Tensor:
        with torch.inference_mode():
            return apply_model(
                model,
                mix,
                shifts=params.shifts,
                split=True,
                overlap=params.overlap,
                device=device,
                callback=_Progress(params.shifts, progress, cancel),
                callback_arg={"audio_length": mix.shape[-1]},
            ).cpu()
