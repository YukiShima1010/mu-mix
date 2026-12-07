import pytest

from mu_mix.cache import delete_cache, format_size, list_cache
from mu_mix.separation.base import STEM_NAMES, SeparationMode


def _make_song(root, name, modes=("fast",), settings=False, size=1000):
    song = root / name
    for mode in modes:
        (song / mode).mkdir(parents=True, exist_ok=True)
        for stem in STEM_NAMES:
            (song / mode / f"{name}_{stem}.wav").write_bytes(b"x" * size)
        (song / mode / "manifest.json").write_text("{}", encoding="utf-8")
    if settings:
        (song / "project.json").write_text("{}", encoding="utf-8")
    return song


def test_list(tmp_path):
    _make_song(tmp_path, "曲A", modes=("fast", "hq"), settings=True)
    (tmp_path / "ただのフォルダ").mkdir()
    (tmp_path / "memo.txt").write_text("x", encoding="utf-8")
    [song] = list_cache(tmp_path)
    assert song.name == "曲A"
    assert song.modes == (SeparationMode.FAST, SeparationMode.HQ)
    assert song.size_bytes == 2 * (6 * 1000 + 2)
    assert song.has_settings
    assert list_cache(tmp_path / "nothing") == []


def test_delete_keeps_exports_and_settings(tmp_path):
    song = _make_song(tmp_path, "s", modes=("fast", "hq"), settings=True)
    (song / "s_mix.wav").write_bytes(b"export")
    (song / "fast" / "mine.wav").write_bytes(b"user file")
    freed = delete_cache(tmp_path, "s")
    assert freed == 2 * (6 * 1000 + 2)
    assert (song / "s_mix.wav").exists()
    assert (song / "project.json").exists()
    assert (song / "fast" / "mine.wav").exists()
    assert not (song / "hq").exists()
    assert list_cache(tmp_path) == []


def test_delete_with_settings_removes_empty_folder(tmp_path):
    song = _make_song(tmp_path, "s", settings=True)
    (song / ".DS_Store").write_bytes(b"mac")
    delete_cache(tmp_path, "s", delete_settings=True)
    assert not song.exists()
    assert tmp_path.exists()


@pytest.mark.parametrize("name", ["", ".", "..", "../other", "a/b"])
def test_delete_rejects_paths_outside(tmp_path, name):
    root = tmp_path / "out"
    root.mkdir()
    with pytest.raises(ValueError):
        delete_cache(root, name)


def test_symlinks_are_not_followed(tmp_path):
    outside = tmp_path / "outside"
    _make_song(outside, "s")
    root = tmp_path / "out"
    root.mkdir()
    try:
        (root / "s").symlink_to(outside / "s", target_is_directory=True)
    except OSError:
        pytest.skip("シンボリックリンクを作れない環境")
    assert list_cache(root) == []
    with pytest.raises(ValueError):
        delete_cache(root, "s")
    assert len(list((outside / "s" / "fast").iterdir())) == 7


def test_format_size():
    assert format_size(380 * 1024**2) == "380 MB"
    assert format_size(int(1.5 * 1024**3)) == "1.5 GB"
