import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from mu_mix.audio.io import AudioLoadError, load_audio, probe, save_wav

SR = 44100


def _sine(seconds: float, channels: int = 2, freq: float = 440.0) -> np.ndarray:
    t = np.arange(int(SR * seconds)) / SR
    wave = 0.5 * np.sin(2 * np.pi * freq * t).astype(np.float32)
    return np.stack([wave] * channels)


def test_save_and_load_roundtrip(tmp_path):
    audio = _sine(0.5)
    path = save_wav(tmp_path / "sub" / "a.wav", audio, SR)
    loaded, sr = load_audio(path)
    assert sr == SR
    assert loaded.shape == audio.shape
    assert loaded.dtype == np.float32
    np.testing.assert_allclose(loaded, audio, atol=1e-5)


def test_save_clips_out_of_range(tmp_path):
    audio = np.array([[2.0, -2.0, 0.5]], dtype=np.float32)
    loaded, _ = load_audio(save_wav(tmp_path / "c.wav", audio, SR))
    assert loaded.max() <= 1.0 and loaded.min() >= -1.0


def test_mono_stays_mono(tmp_path):
    path = save_wav(tmp_path / "m.wav", _sine(0.1, channels=1), SR)
    loaded, _ = load_audio(path)
    assert loaded.shape[0] == 1


def test_probe_reports_duration(tmp_path):
    path = save_wav(tmp_path / "p.wav", _sine(1.0), SR)
    info = probe(path)
    assert info.samplerate == SR
    assert info.channels == 2
    assert info.duration_sec == pytest.approx(1.0)


def test_too_long_is_rejected(tmp_path):
    path = save_wav(tmp_path / "long.wav", _sine(2.0), SR)
    with pytest.raises(AudioLoadError, match="長すぎます"):
        load_audio(path, max_duration_sec=1.0)


def test_missing_file(tmp_path):
    with pytest.raises(AudioLoadError, match="見つかりません"):
        load_audio(tmp_path / "nope.wav")


def test_unsupported_extension(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("hello")
    with pytest.raises(AudioLoadError, match="対応していない形式"):
        load_audio(p)


def test_broken_file(tmp_path):
    p = tmp_path / "broken.wav"
    p.write_bytes(b"not audio at all")
    with pytest.raises(AudioLoadError):
        load_audio(p)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg がない")
def test_m4a_via_ffmpeg(tmp_path):
    wav = save_wav(tmp_path / "src.wav", _sine(0.5), SR)
    m4a = tmp_path / "song.m4a"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-c:a", "aac", str(m4a)], check=True
    )
    with pytest.raises(sf.LibsndfileError):
        sf.info(str(m4a))  # soundfile では読めないことの確認
    audio, sr = load_audio(m4a)
    assert sr == SR
    assert audio.shape[0] == 2
    assert abs(audio.shape[1] - SR * 0.5) < SR * 0.1  # AAC はパディングで少し長さが変わる


def test_find_tool_searches_homebrew_on_macos(monkeypatch, tmp_path):
    """Finder から起動した .app は PATH に Homebrew が無い。"""
    from mu_mix.audio import io

    calls = []

    def which(tool, path=None):
        calls.append(path)
        return None if path is None else f"/opt/homebrew/bin/{tool}"

    monkeypatch.setattr(io.shutil, "which", which)
    monkeypatch.setattr(io.sys, "platform", "darwin")
    assert io._find_tool("ffmpeg") == "/opt/homebrew/bin/ffmpeg"
    assert "/opt/homebrew/bin" in calls[1]
    monkeypatch.setattr(io.sys, "platform", "linux")
    assert io._find_tool("ffmpeg") is None
