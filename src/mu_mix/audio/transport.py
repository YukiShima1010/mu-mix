"""再生位置・シーク・A-B ループと、ゲインを掛けた合成（M-04, M-05, M-09）。

レンダースレッドからだけ呼ばれる（スレッドセーフではない）。
"""

from __future__ import annotations

import numpy as np

LOOP_XFADE_SEC = 0.010  # ループの継ぎ目のクロスフェード
MIN_LOOP_SEC = 0.1


class Transport:
    def __init__(self, stems: np.ndarray, samplerate: int) -> None:
        if stems.ndim != 3 or stems.shape[1] != 2:
            raise ValueError("stems は float32[パート数, 2, N] である必要があります")
        self.stems = stems
        self.samplerate = samplerate
        self.pos = 0
        self.loop: tuple[int, int] | None = None  # サンプル単位 (A, B)
        self.loop_enabled = False
        self.finished = False
        self._prev_gains: np.ndarray | None = None
        self._xfade = max(int(LOOP_XFADE_SEC * samplerate), 1)
        self.last_peaks = np.zeros(stems.shape[0], dtype=np.float32)

    @property
    def length(self) -> int:
        return self.stems.shape[2]

    def seek(self, sample: int) -> None:
        self.pos = int(np.clip(sample, 0, self.length))
        self.finished = self.pos >= self.length

    def set_loop(self, a: int, b: int) -> bool:
        """区間を設定する。短すぎる・範囲外なら False を返して何もしない。"""
        a, b = sorted((int(a), int(b)))
        a, b = max(a, 0), min(b, self.length)
        if b - a < MIN_LOOP_SEC * self.samplerate:
            return False
        self.loop = (a, b)
        return True

    def replace_stems(self, stems: np.ndarray) -> None:
        """段階モード（M4）で高品質版に差し替える。位置は保つ。"""
        self.stems = stems
        self.seek(self.pos)
        if self.loop is not None and self.loop[1] > self.length:
            self.loop = None

    def read(self, n: int, gains: np.ndarray) -> np.ndarray:
        """ゲインを掛けて合成した ``float32[2, n]`` を返し、位置を進める。

        曲末を過ぎた分は 0 で埋め、``finished`` を立てる。
        """
        out = np.zeros((2, n), dtype=np.float32)
        gains = np.asarray(gains, dtype=np.float32)
        prev = self._prev_gains if self._prev_gains is not None else gains
        ramp = None
        if not np.array_equal(prev, gains):
            # ジッパーノイズ防止: ブロック内で前回のゲインから直線的に変える
            t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
            ramp = prev[:, None] + (gains - prev)[:, None] * t[None, :]
        self._prev_gains = gains.copy()

        active_loop = self.loop if (self.loop_enabled and self.loop is not None) else None
        if active_loop is not None and not (active_loop[0] <= self.pos < active_loop[1]):
            self.pos = active_loop[0]

        peaks = np.zeros(self.stems.shape[0], dtype=np.float32)
        done = 0
        while done < n:
            end = active_loop[1] if active_loop is not None else self.length
            take = min(n - done, end - self.pos)
            if take <= 0:
                if active_loop is None:
                    self.finished = True
                    break
                self.pos = active_loop[0]
                continue
            seg = self.stems[:, :, self.pos : self.pos + take]
            g = ramp[:, done : done + take] if ramp is not None else gains[:, None]
            out[:, done : done + take] = np.einsum(
                "sn,scn->cn", np.broadcast_to(g, (seg.shape[0], take)), seg
            )
            peaks = np.maximum(peaks, np.abs(seg).max(axis=(1, 2)) * g.max(axis=1))
            self.pos += take
            done += take
            if active_loop is not None and self.pos >= active_loop[1]:
                self._loop_crossfade(out, done, active_loop, gains)
                self.pos = active_loop[0]
        self.last_peaks = peaks
        return out

    def _loop_crossfade(self, out: np.ndarray, done: int, loop: tuple[int, int], gains) -> None:
        """B → A の継ぎ目を滑らかにする。

        出力の末尾 x サンプル（B の直前）をフェードアウトしながら、ステム上の A の直前 x サンプル
        （A-x〜A）をフェードインで重ねる。重ね終わりが A の直前の音になるので、
        次のブロックで A から読み始めると波形がそのままつながる。
        A-x が 0 未満のときは A〜A+x を使う（曲頭ループ。わずかに重複するが段差は出ない）。
        """
        x = min(self._xfade, done, loop[1] - loop[0])
        if x <= 0:
            return
        a = loop[0]
        start = a - x if a - x >= 0 else a
        seg = self.stems[:, :, start : start + x]
        if seg.shape[2] < x:
            return
        incoming = np.einsum("s,scn->cn", gains, seg)
        fade_in = np.linspace(0.0, 1.0, x, dtype=np.float32)
        out[:, done - x : done] = out[:, done - x : done] * (1.0 - fade_in) + incoming * fade_in
