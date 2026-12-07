"""マスターのピークリミッター（M-11）。音が割れないよう、天井を超える分だけ音量を下げる。"""

from __future__ import annotations

import numpy as np

CEILING = 0.98  # 約 -0.2 dBFS


class Limiter:
    def __init__(self, samplerate: int, ceiling: float = CEILING, release_sec: float = 0.25):
        self.ceiling = ceiling
        self.release_sec = release_sec
        self.samplerate = samplerate
        self.gain = 1.0  # 現在のゲイン（1.0 = 何もしない）

    def reset(self) -> None:
        self.gain = 1.0

    def process(self, x: np.ndarray) -> np.ndarray:
        """``float32[channels, n]`` を処理して返す（入力は書き換えない）。"""
        n = x.shape[1]
        if n == 0:
            return x
        peak = float(np.abs(x).max())
        needed = self.ceiling / peak if peak > self.ceiling else 1.0
        # リリース: ブロック長ぶん 1.0 に近づける
        coeff = float(np.exp(-n / (self.release_sec * self.samplerate)))
        released = 1.0 - (1.0 - self.gain) * coeff
        target = min(needed, released)
        if target < self.gain:
            # アタック: ブロックの頭 1.5 ms で必要なゲインまで下げる（先読みなし）。
            # その間に天井を超えた分は最後のクリップで抑える。
            k = min(n, max(1, int(0.0015 * self.samplerate)))
            ramp = np.full(n, target, dtype=np.float32)
            ramp[:k] = np.linspace(self.gain, target, k, endpoint=False, dtype=np.float32)
        else:
            ramp = np.linspace(self.gain, target, n, dtype=np.float32)
        self.gain = target
        y = x * ramp[None, :]
        return np.clip(y, -1.0, 1.0, out=y)
