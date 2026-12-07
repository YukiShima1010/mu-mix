"""Transport → 速度変更 → マスター → リミッターをつなぎ、出力サンプルを作る。

スレッドに依存しない純粋な処理。Player のレンダースレッドと、書き出し（--render, X-01）で使う。
操作（シーク・速度・ループ）は ``post()`` でコマンドとして積み、``render()`` の頭で反映する。
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from mu_mix.audio.limiter import Limiter
from mu_mix.audio.mixer import MixerState
from mu_mix.audio.timestretch import (
    Resampler,
    Wsola,
    clamp_semitones,
    clamp_speed,
    pitch_ratio,
)
from mu_mix.audio.transport import Transport

FADE_SEC = 0.005  # シーク・速度経路の切り替え時のフェード


@dataclass(frozen=True)
class Seek:
    sample: int


@dataclass(frozen=True)
class SetSpeed:
    speed: float


@dataclass(frozen=True)
class SetPitch:
    semitones: int


@dataclass(frozen=True)
class SetLoopGap:
    seconds: float
    click: bool = False


@dataclass(frozen=True)
class SetLoop:
    a: int | None  # None = 区間をクリア
    b: int | None = None


@dataclass(frozen=True)
class EnableLoop:
    on: bool


@dataclass(frozen=True)
class ReplaceStems:
    stems: np.ndarray


Command = Seek | SetSpeed | SetPitch | SetLoopGap | SetLoop | EnableLoop | ReplaceStems


class Renderer:
    def __init__(self, stems: np.ndarray, samplerate: int, state: MixerState | None = None):
        self.samplerate = samplerate
        self.state = state or MixerState()
        self.transport = Transport(stems, samplerate)
        self.stretcher = Wsola(channels=2)
        self.limiter = Limiter(samplerate)
        self.resampler = Resampler(channels=2)
        self.speed = 1.0
        self.semitones = 0
        self._commands: queue.SimpleQueue[Command] = queue.SimpleQueue()
        self._pending = np.zeros((2, 0), dtype=np.float32)  # WSOLA 出力の余り
        self._fade = max(int(FADE_SEC * samplerate), 1)
        self._fade_in_left = 0
        self.master_peak = np.zeros(2, dtype=np.float32)  # L / R

    # ---- 操作（どのスレッドからでも呼べる）----
    def post(self, cmd: Command) -> None:
        self._commands.put(cmd)

    # ---- 状態 ----
    @property
    def finished(self) -> bool:
        # 未処理の操作（先頭へのシークなど）があれば、まだ終わっていない扱い
        return self.transport.finished and self._pending.shape[1] == 0 and self._commands.empty()

    def latency_samples(self) -> int:
        """出力に出るまでの遅延（ステム上のサンプル数換算）。"""
        if not self.processing:
            return 0
        rate = self.stretcher.speed  # WSOLA の入力 1 サンプル ≒ ステム 1 サンプル
        buffered = self.resampler.buffered() * rate if self.semitones else 0.0
        return int(self.stretcher.lag() + buffered + self._pending.shape[1] * self.speed)

    @property
    def processing(self) -> bool:
        """速度 100%・キー 0 以外のとき、WSOLA（とリサンプル）を通す。"""
        return self.speed != 1.0 or self.semitones != 0

    # ---- 処理 ----
    def render(self, n: int) -> np.ndarray:
        """出力 ``float32[2, n]`` を作る。曲末を過ぎたら無音。"""
        out = np.empty((2, n), dtype=np.float32)
        fade_out_tail = self._apply_commands()
        k = 0
        if fade_out_tail is not None:
            # 旧経路の最後の数 ms をフェードアウトして先頭に置き、残りを新経路で埋める
            k = min(fade_out_tail.shape[1], n)
            out[:, :k] = fade_out_tail[:, :k]
        new = self._render_path(n - k)
        if self._fade_in_left > 0:
            self._apply_fade_in(new)
        out[:, k:] = new

        out *= np.float32(self.state.master_gain())
        out = self.limiter.process(out)
        self.master_peak = np.abs(out).max(axis=1) if n else np.zeros(2, dtype=np.float32)
        return out

    def _render_path(self, n: int) -> np.ndarray:
        if n <= 0:
            return np.zeros((2, 0), dtype=np.float32)
        gains = self.state.effective_gains()
        if not self.processing:
            return self.transport.read(n, gains)
        chunks = [self._pending]
        have = self._pending.shape[1]
        while have < n:
            need = self.stretcher.input_needed()
            if need:
                self.stretcher.push(self.transport.read(need, gains))
            y = self.stretcher.step()
            if self.semitones:
                y = self.resampler.process(y)
            chunks.append(y)
            have += y.shape[1]
        buf = np.concatenate(chunks, axis=1)
        self._pending = buf[:, n:]
        return buf[:, :n]

    def _apply_commands(self) -> np.ndarray | None:
        """溜まった操作を反映する。経路が切り替わるときは旧経路のフェードアウト分を返す。"""
        tail = None
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                break
            if isinstance(cmd, Seek):
                self.transport.seek(cmd.sample)
                self._reset_path()
            elif isinstance(cmd, SetSpeed | SetPitch):
                speed, semitones = self.speed, self.semitones
                if isinstance(cmd, SetSpeed):
                    speed = clamp_speed(cmd.speed)
                else:
                    semitones = clamp_semitones(cmd.semitones)
                if (speed, semitones) == (self.speed, self.semitones):
                    continue
                if (speed != 1.0 or semitones != 0) != self.processing:
                    # 素通し ⇔ WSOLA の切り替え: 旧経路をフェードアウトしてから新経路をフェードイン
                    if tail is None:
                        tail = self._render_path(self._fade)
                        tail *= np.linspace(1.0, 0.0, tail.shape[1], dtype=np.float32)[None, :]
                    # WSOLA が先読みしていた分だけ戻してから切り替える（音が飛ばないように）
                    resume = self.transport.pos - self.latency_samples()
                    self.speed, self.semitones = speed, semitones
                    if resume < self.transport.pos:
                        self.transport.seek(max(resume, 0))
                    self._reset_path()
                else:
                    if semitones == 0 or self.semitones == 0:
                        self.resampler.reset()
                    self.speed, self.semitones = speed, semitones
                self._sync_stretch()
            elif isinstance(cmd, SetLoopGap):
                self.transport.set_loop_gap(cmd.seconds, cmd.click)
            elif isinstance(cmd, SetLoop):
                if cmd.a is None:
                    self.transport.loop = None
                else:
                    self.transport.set_loop(cmd.a, cmd.b)
            elif isinstance(cmd, EnableLoop):
                self.transport.loop_enabled = cmd.on
            elif isinstance(cmd, ReplaceStems):
                self.transport.replace_stems(cmd.stems)
        return tail

    def _sync_stretch(self) -> None:
        """長さを「速度 ÷ 音程比」倍にしてから音程比の速さで読み直す。

        結果として、長さは速度どおりで、音程だけが変わる。
        """
        ratio = pitch_ratio(self.semitones)
        self.stretcher.speed = self.speed / ratio
        self.resampler.ratio = ratio

    def _reset_path(self) -> None:
        self.stretcher.reset()
        self.resampler.reset()
        self._sync_stretch()
        self._pending = np.zeros((2, 0), dtype=np.float32)
        self._fade_in_left = self._fade

    def _apply_fade_in(self, out: np.ndarray) -> None:
        done = self._fade - self._fade_in_left
        k = min(self._fade_in_left, out.shape[1])
        ramp = (np.arange(done, done + k, dtype=np.float32) + 1) / self._fade
        out[:, :k] *= ramp[None, :]
        self._fade_in_left -= k

    def render_all(
        self,
        block: int = 4096,
        progress: Callable[[float], None] | None = None,
        cancel: threading.Event | None = None,
    ) -> np.ndarray:
        """最初から最後まで書き出す（ループは無視）。X-01 の土台。

        ``cancel`` がセットされたら ``RenderCancelled`` を送出する。
        """
        self.transport.loop_enabled = False
        self._apply_pending_speed()
        length = max(self.transport.length, 1)
        chunks = []
        while not self.transport.finished:
            if cancel is not None and cancel.is_set():
                raise RenderCancelled()
            chunks.append(self.render(block))
            if progress is not None:
                progress(min(self.transport.pos / length, 1.0))
        # WSOLA の遅延分の余韻を出し切る
        if self.processing:
            tail = (self.stretcher.latency + self.stretcher.frame) * 2
            chunks.append(self.render(int(tail / min(self.stretcher.speed, 1.0))))
        out = np.concatenate(chunks, axis=1) if chunks else np.zeros((2, 0), np.float32)
        expected = int(round(self.transport.length / self.speed))
        return out[:, :expected]

    def _apply_pending_speed(self) -> None:
        """書き出し開始前の SetSpeed などを、フェード処理なしで反映する。"""
        tail = self._apply_commands()
        if tail is not None:
            # 書き出しの頭で経路を切り替えた場合は、最初からやり直す
            self.transport.seek(0)
            self._reset_path()
            self._fade_in_left = 0


class RenderCancelled(Exception):
    """書き出しがキャンセルされた。"""
