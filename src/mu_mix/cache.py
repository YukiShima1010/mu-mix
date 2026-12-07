"""保存した分離結果（キャッシュ）の一覧と削除（E-05）。

消すのは mu-mix 自身が作ったファイルだけにする::

    <出力先>/<曲名>/<fast|hq>/<曲名>_<パート>.wav と manifest.json
    <出力先>/<曲名>/project.json   （指定したときだけ）

書き出したミックスなど、それ以外のファイルと、元の曲のファイルには触れない。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from mu_mix.project import PROJECT_NAME
from mu_mix.separation.base import STEM_NAMES, SeparationMode
from mu_mix.stems import MANIFEST_NAME


@dataclass(frozen=True)
class CachedSong:
    name: str  # 出力先の下のフォルダ名
    modes: tuple[SeparationMode, ...]
    size_bytes: int  # 削除で空く容量（分離した音声）
    modified: float  # 最後に更新した時刻（epoch 秒）
    has_settings: bool


def _cache_files(song_dir: Path, mode: SeparationMode) -> Iterator[Path]:
    """1 つのモードのフォルダにある、mu-mix が作ったファイル。"""
    directory = song_dir / mode.value
    if directory.is_symlink() or not directory.is_dir():
        return
    names = [f"{song_dir.name}_{stem}.wav" for stem in STEM_NAMES] + [MANIFEST_NAME]
    for name in names:
        path = directory / name
        if path.is_file():
            yield path


def list_cache(output_root: Path) -> list[CachedSong]:
    """分離結果がある曲を、新しい順に返す。"""
    if not output_root.is_dir():
        return []
    songs = []
    for song_dir in output_root.iterdir():
        if song_dir.is_symlink() or not song_dir.is_dir():
            continue
        modes, stats = [], []
        for mode in SeparationMode:
            found = [p.stat() for p in _cache_files(song_dir, mode)]
            if found:
                modes.append(mode)
                stats.extend(found)
        if not modes:
            continue
        songs.append(
            CachedSong(
                name=song_dir.name,
                modes=tuple(modes),
                size_bytes=sum(s.st_size for s in stats),
                modified=max(s.st_mtime for s in stats),
                has_settings=(song_dir / PROJECT_NAME).is_file(),
            )
        )
    return sorted(songs, key=lambda s: s.modified, reverse=True)


def delete_cache(output_root: Path, name: str, delete_settings: bool = False) -> int:
    """1 曲分の分離結果を削除し、空いたバイト数を返す。空になったフォルダも消す。"""
    song_dir = output_root / name
    if song_dir.parent != output_root or name in ("", ".", "..") or song_dir.is_symlink():
        raise ValueError(f"削除できないフォルダです: {name}")
    freed = 0
    for mode in SeparationMode:
        for path in list(_cache_files(song_dir, mode)):
            freed += path.stat().st_size
            path.unlink()
        _remove_if_empty(song_dir / mode.value)
    if delete_settings:
        (song_dir / PROJECT_NAME).unlink(missing_ok=True)
    _remove_if_empty(song_dir)
    return freed


def _remove_if_empty(directory: Path) -> None:
    if directory.is_dir() and not directory.is_symlink():
        # macOS が自動で作る .DS_Store だけが残った場合は空とみなす
        if [p.name for p in directory.iterdir()] == [".DS_Store"]:
            (directory / ".DS_Store").unlink()
        if not any(directory.iterdir()):
            directory.rmdir()


def format_size(size_bytes: int) -> str:
    if size_bytes >= 1024**3:
        return f"{size_bytes / 1024**3:.1f} GB"
    return f"{size_bytes / 1024**2:.0f} MB"
