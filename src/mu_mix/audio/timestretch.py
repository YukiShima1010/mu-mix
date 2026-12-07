"""音程を変えずに再生速度を変える、ストリーミング WSOLA（M-10）。

WSOLA（Waveform Similarity Overlap-Add）: 入力から長さ L の断片を、前の断片と波形が
自然につながる位置を探しながら切り出し、Hann 窓で 50% ずつ重ねて出力する。
入力を読み進める量（分析ホップ）を ``合成ホップ × 速度`` にすることで長さだけが変わる。

使い方（引っ張り型）::

    ts = Wsola(channels=2)
    ts.speed = 0.8
    while 出力が足りない:
        need = ts.input_needed()
        if need:
            ts.push(次の入力 need サンプル)
        out = ts.step()      # 合成ホップ分（既定 1024 サンプル）
"""

from __future__ import annotations

import numpy as np

MIN_SPEED = 0.5
MAX_SPEED = 1.5
# WSOLA 内部の範囲。キー変更（M-13）で「速度 ÷ 音程比」を渡すため、画面の速度より広い
WSOLA_MIN = 0.25
WSOLA_MAX = 3.0
MIN_SEMITONES = -6
MAX_SEMITONES = 6


def clamp_semitones(semitones: float) -> int:
    """M-13: 半音単位、-6〜+6。"""
    return int(min(max(round(float(semitones)), MIN_SEMITONES), MAX_SEMITONES))


def pitch_ratio(semitones: int) -> float:
    return float(2.0 ** (semitones / 12.0))


def clamp_speed(speed: float) -> float:
    """M-10: 50%〜150%、5% 刻みに丸める。"""
    s = round(float(speed) * 20) / 20
    return float(min(max(s, MIN_SPEED), MAX_SPEED))


class Wsola:
    def __init__(
        self,
        channels: int = 2,
        frame: int = 2048,
        synth_hop: int = 1024,
        tolerance: int = 512,
    ) -> None:
        if frame != 2 * synth_hop:
            raise ValueError("frame は synth_hop の 2 倍にしてください（Hann 窓の 50% 重ね）")
        self.channels = channels
        self.frame = frame
        self.hop = synth_hop
        self.tol = tolerance
        # 周期的 Hann 窓: 50% 重ねで和がちょうど 1 になる
        n = np.arange(frame)
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * n / frame)).astype(np.float32)
        self._speed = 1.0
        self.reset()

    @property
    def speed(self) -> float:
        return self._speed

    @speed.setter
    def speed(self, value: float) -> None:
        self._speed = float(min(max(value, WSOLA_MIN), WSOLA_MAX))

    @property
    def latency(self) -> int:
        """入力から出力までのおおよその遅延（入力サンプル数）。"""
        return self.frame + self.tol

    def lag(self) -> int:
        """push 済みの入力の末尾と、次に出力される音の入力上の位置との差（サンプル数）。"""
        src = self._prev + self.hop if self._prev is not None else int(self._ana_pos)
        return max(0, self._buf_end() - src)

    def reset(self) -> None:
        self._buf = np.zeros((self.channels, 0), dtype=np.float32)
        self._buf_start = 0  # _buf[:, 0] の絶対位置
        self._ana_pos = 0.0  # 次に切り出す理想位置（絶対）
        self._prev: int | None = None  # 前回実際に切り出した位置
        self._acc = np.zeros((self.channels, self.frame), dtype=np.float32)

    def _buf_end(self) -> int:
        return self._buf_start + self._buf.shape[1]

    def input_needed(self) -> int:
        """次の step() に必要な追加入力サンプル数。0 なら step() できる。"""
        p = int(round(self._ana_pos))
        need_end = p + self.frame + (self.tol if self._prev is not None else 0)
        return max(0, need_end - self._buf_end())

    def push(self, x: np.ndarray) -> None:
        if x.shape[0] != self.channels:
            raise ValueError("チャンネル数が違います")
        self._buf = np.concatenate([self._buf, x.astype(np.float32, copy=False)], axis=1)

    def step(self) -> np.ndarray:
        """合成ホップ分の出力 ``float32[channels, hop]`` を返す。"""
        if self.input_needed() > 0:
            raise RuntimeError("入力が足りません。input_needed() 分を push() してください")
        p = int(round(self._ana_pos))
        pos = p if self._prev is None else p + self._best_offset(p)
        i = pos - self._buf_start
        frame = self._buf[:, i : i + self.frame]
        self._acc += frame * self.window
        out = self._acc[:, : self.hop].copy()
        self._acc[:, : self.frame - self.hop] = self._acc[:, self.hop :]
        self._acc[:, self.frame - self.hop :] = 0.0
        self._prev = pos
        self._ana_pos += self.hop * self._speed
        self._trim()
        return out

    def _best_offset(self, p: int) -> int:
        """前回の断片の「自然な続き」と最も似ている位置のずれ δ（-tol〜+tol）を探す。"""
        overlap = self.frame - self.hop
        t0 = self._prev + self.hop - self._buf_start
        template = self._buf[:, t0 : t0 + overlap].mean(axis=0)
        lo = max(p - self.tol, self._buf_start)
        hi = p + self.tol  # input_needed() で hi + frame までは揃っている
        r0 = lo - self._buf_start
        region = self._buf[:, r0 : r0 + (hi - lo) + overlap].mean(axis=0)
        corr = np.correlate(region, template, mode="valid")  # 長さ hi-lo+1
        energy_cs = np.concatenate([[0.0], np.cumsum(region.astype(np.float64) ** 2)])
        energy = energy_cs[overlap:] - energy_cs[:-overlap]
        t_norm = float(np.sqrt(np.dot(template, template))) + 1e-9
        score = corr / (np.sqrt(np.maximum(energy, 0.0)) * t_norm + 1e-9)
        deltas = np.arange(lo, hi + 1) - p
        # 同点なら |δ| が小さいほうを選ぶ（100% 近くで余計なずれを作らない）
        score = score - 1e-4 * np.abs(deltas) / self.tol
        return int(deltas[int(np.argmax(score))])

    def _trim(self) -> None:
        """もう使わない古い入力を捨てる。"""
        keep_from = min(self._prev + self.hop, int(self._ana_pos)) - self.tol
        drop = keep_from - self._buf_start
        if drop > 0:
            self._buf = self._buf[:, drop:]
            self._buf_start += drop


class Resampler:
    """ストリーミングの線形補間リサンプラー（キー変更用）。

    ``ratio`` 個の入力ごとに 1 個を出力する（ratio > 1 で音が高く・短くなる）。
    """

    def __init__(self, channels: int = 2) -> None:
        self.channels = channels
        self.ratio = 1.0
        self.reset()

    def reset(self) -> None:
        self._buf = np.zeros((self.channels, 0), dtype=np.float32)
        self._t = 0.0  # 次に出力する位置（_buf 上、小数）

    def buffered(self) -> float:
        """まだ出力に使っていない入力の量（サンプル数）。"""
        return max(self._buf.shape[1] - self._t, 0.0)

    def process(self, x: np.ndarray) -> np.ndarray:
        buf = np.concatenate([self._buf, x.astype(np.float32, copy=False)], axis=1)
        avail = buf.shape[1] - 1  # 補間には i と i+1 が要る
        if avail <= self._t:
            self._buf = buf
            return np.zeros((self.channels, 0), dtype=np.float32)
        count = int(np.ceil((avail - self._t) / self.ratio))
        pos = self._t + np.arange(count) * self.ratio
        i = pos.astype(np.int64)
        frac = (pos - i).astype(np.float32)[None, :]
        out = buf[:, i] * (1.0 - frac) + buf[:, i + 1] * frac
        next_t = self._t + count * self.ratio
        drop = int(next_t)
        self._buf = buf[:, drop:]
        self._t = next_t - drop
        return out.astype(np.float32, copy=False)
