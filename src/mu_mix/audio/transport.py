"""再生位置・シーク・A-B ループと、ゲインを掛けた合成（M-04, M-05, M-09, M-14）。

レンダースレッドからだけ呼ばれる（スレッドセーフではない）。
"""

from __future__ import annotations

import numpy as np

LOOP_XFADE_SEC = 0.010  # ループの継ぎ目のクロスフェード
MIN_LOOP_SEC = 0.1
MAX_LOOP_GAP_SEC = 4.0
CLICK_SEC = 0.04


def make_click(samplerate: int, freq: float) -> np.ndarray:
    """カウント音: 短い減衰するサイン波。"""
    t = np.arange(int(CLICK_SEC * samplerate)) / samplerate
    return (0.35 * np.sin(2 * np.pi * freq * t) * np.exp(-t * 60)).astype(np.float32)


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
        self.last_peaks = np.zeros((stems.shape[0], 2), dtype=np.float32)  # [パート, L/R]
        # M-14: ループ前の間
        self.loop_gap = 0  # サンプル数
        self.count_click = False
        self._gap_left = 0
        self._fade_in_left = 0
        self._click = make_click(samplerate, 1000.0)
        self._click_last = make_click(samplerate, 1500.0)  # 最後の 1 回は高い音

    @property
    def length(self) -> int:
        return self.stems.shape[2]

    def seek(self, sample: int) -> None:
        self.pos = int(np.clip(sample, 0, self.length))
        self.finished = self.pos >= self.length
        self._gap_left = 0
        self._fade_in_left = 0

    def set_loop_gap(self, seconds: float, click: bool) -> None:
        seconds = min(max(float(seconds), 0.0), MAX_LOOP_GAP_SEC)
        self.loop_gap = int(round(seconds * self.samplerate))
        self.count_click = click
        if self.loop_gap == 0:
            self._gap_left = 0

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

        peaks = np.zeros((self.stems.shape[0], 2), dtype=np.float32)
        done = 0
        while done < n:
            if self._gap_left > 0:
                if active_loop is None:
                    self._gap_left = 0
                    continue
                g = min(n - done, self._gap_left)
                if self.count_click:
                    self._add_clicks(out, done, g)
                self._gap_left -= g
                done += g
                continue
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
            if self._fade_in_left > 0:
                self._apply_fade_in(out, done, take)
            peaks = np.maximum(peaks, np.abs(seg).max(axis=2) * g.max(axis=1)[:, None])
            self.pos += take
            done += take
            if active_loop is not None and self.pos >= active_loop[1]:
                if self.loop_gap > 0:
                    self._fade_out(out, done)
                    self._gap_left = self.loop_gap
                    self._fade_in_left = self._xfade
                else:
                    self._loop_crossfade(out, done, active_loop, gains)
                self.pos = active_loop[0]
        self.last_peaks = peaks
        return out

    def _fade_out(self, out: np.ndarray, done: int) -> None:
        x = min(self._xfade, done)
        out[:, done - x : done] *= np.linspace(1.0, 0.0, x, dtype=np.float32)[None, :]

    def _apply_fade_in(self, out: np.ndarray, start: int, take: int) -> None:
        k = min(self._fade_in_left, take)
        done = self._xfade - self._fade_in_left
        ramp = (np.arange(done, done + k, dtype=np.float32) + 1) / self._xfade
        out[:, start : start + k] *= ramp[None, :]
        self._fade_in_left -= k

    def _add_clicks(self, out: np.ndarray, done: int, g: int) -> None:
        """間の中で 1 秒ごとにカウント音を重ねる。"""
        offset = self.loop_gap - self._gap_left  # 間の中での位置
        beats = int(np.ceil(self.loop_gap / self.samplerate))
        for k in range(beats):
            click = self._click_last if k == beats - 1 else self._click
            start = k * self.samplerate
            s0, s1 = max(start, offset), min(start + click.size, offset + g)
            if s0 < s1:
                out[:, done + s0 - offset : done + s1 - offset] += click[s0 - start : s1 - start]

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
