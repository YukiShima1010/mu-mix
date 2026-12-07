import json
import os

import numpy as np

from mu_mix.audio.io import save_wav
from mu_mix.pipeline import separate_file
from mu_mix.separation.base import STEM_NAMES, SeparationMode
from mu_mix.stems import MANIFEST_NAME, find_existing, safe_name, stem_path

SR = 44100


def _song(tmp_path, name="My Song.wav", seconds=0.3):
    audio = (0.3 * np.random.default_rng(0).standard_normal((2, int(SR * seconds)))).astype(
        np.float32
    )
    return save_wav(tmp_path / "in" / name, audio, SR), audio


def test_safe_name():
    assert safe_name('a/b:c*?"<>|') == "a_b_c______"
    assert safe_name("夜に駆ける") == "夜に駆ける"
    assert safe_name("  ..") == "untitled"
    # Windows の予約語と長すぎる名前
    assert safe_name("CON") == "_CON"
    assert safe_name("nul.live") == "_nul.live"
    assert safe_name("console") == "console"
    assert len(safe_name("あ" * 200)) == 80


def test_separate_writes_six_wavs(tmp_path, fake_separator):
    src, audio = _song(tmp_path)
    out = tmp_path / "out"
    stems, reused = separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    assert not reused
    assert stems.directory == out / "My Song" / "fast"
    assert list(stems.paths) == list(STEM_NAMES)
    for name, path in stems.paths.items():
        assert path == stem_path(out, src, SeparationMode.FAST, name)
        assert path.name == f"My Song_{name}.wav"
        assert path.is_file()
    manifest = json.loads((stems.directory / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["mode"] == "fast"
    assert manifest["device"] == "fake"


def test_reuse_skips_separation(tmp_path, fake_separator):
    src, _ = _song(tmp_path)
    out = tmp_path / "out"
    separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    stems, reused = separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    assert reused
    assert fake_separator.calls == 1


def test_modes_are_stored_separately(tmp_path, fake_separator):
    src, _ = _song(tmp_path)
    out = tmp_path / "out"
    separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    assert find_existing(out, src, SeparationMode.HQ) is None
    stems, reused = separate_file(src, SeparationMode.HQ, out, fake_separator, "fake")
    assert not reused
    assert stems.directory.name == "hq"


def test_force_reseparates(tmp_path, fake_separator):
    src, _ = _song(tmp_path)
    out = tmp_path / "out"
    separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    separate_file(src, SeparationMode.FAST, out, fake_separator, "fake", reuse=False)
    assert fake_separator.calls == 2


def test_changed_source_is_not_reused(tmp_path, fake_separator):
    src, _ = _song(tmp_path)
    out = tmp_path / "out"
    separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    st = src.stat()
    os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    assert find_existing(out, src, SeparationMode.FAST) is None


def test_missing_stem_file_is_not_reused(tmp_path, fake_separator):
    src, _ = _song(tmp_path)
    out = tmp_path / "out"
    stems, _ = separate_file(src, SeparationMode.FAST, out, fake_separator, "fake")
    stems.paths["bass"].unlink()
    assert find_existing(out, src, SeparationMode.FAST) is None


def test_stems_sum_back_to_mix(tmp_path, fake_separator):
    from mu_mix.audio.io import load_audio

    src, _ = _song(tmp_path)
    mix, _ = load_audio(src)  # 保存時のクリップ後の値と比べる
    stems, _ = separate_file(src, SeparationMode.FAST, tmp_path / "out", fake_separator, "fake")
    total = sum(load_audio(p)[0] for p in stems.paths.values())
    np.testing.assert_allclose(total, mix, atol=1e-4)
