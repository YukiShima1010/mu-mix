"""ステムの保存と再利用（E-01〜E-03, S-08）。

保存先: ``<出力先>/<曲名>/<fast|hq>/<曲名>_<パート名>.wav``
同じフォルダに ``manifest.json`` を置き、元ファイルが変わっていなければ再利用する。
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from mu_mix.audio.io import save_wav
from mu_mix.separation.base import STEM_NAMES, SeparationMode, SeparationResult

MANIFEST_NAME = "manifest.json"
PROJECT_NAME = "project.json"  # 曲ごとの設定（project.py）
MANIFEST_VERSION = 1


def default_output_root() -> Path:
    """E-02: 既定の保存先 ``~/Music/mu-mix``。"""
    return Path.home() / "Music" / "mu-mix"


# Windows でファイル名・フォルダ名にできない予約語
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)
}
# Windows のパス長制限（260 文字）に当たらないようにする。曲名はフォルダ名とファイル名の 2 回使う
MAX_NAME_LENGTH = 80


def safe_name(name: str) -> str:
    """ファイル名に使えない文字を置き換える（日本語はそのまま残す）。

    どの OS でも同じ名前になるよう、Windows の制約（予約語・末尾の点と空白・長さ）にも合わせる。
    """
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    cleaned = cleaned[:MAX_NAME_LENGTH].rstrip(" .")
    if cleaned.split(".")[0].strip().upper() in _WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned or "untitled"


# 同じ名前の曲を「曲名 (2)」…に分けるときの上限と、番号の抜けをどこまで読み飛ばすか
MAX_SAME_NAME = 99
_MAX_GAP = 5


def read_json(path: Path) -> dict | None:
    """JSON のオブジェクトを読む。無い・壊れているときは None。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _same_song(recorded: str, size: object, source: Path) -> bool:
    """保存データに記録された曲と、``source`` が同じ曲か。"""
    old = Path(recorded)
    if os.path.normcase(str(old.resolve())) == os.path.normcase(str(source.resolve())):
        return True
    if os.path.exists(recorded):  # 権限が無い場合も例外にせず False
        return False
    # 記録されたファイルが無い = 移動したとみなす。大きさが分かるときは一致も確かめる
    if size is None:
        return True
    try:
        return source.stat().st_size == size
    except OSError:
        return False


def _owner(directory: Path, source: Path) -> bool | None:
    """フォルダがこの曲のものなら True、別の曲なら False、分からなければ None。"""
    records = []
    for mode in SeparationMode:
        recorded = (read_json(directory / mode.value / MANIFEST_NAME) or {}).get("source")
        if isinstance(recorded, dict) and isinstance(recorded.get("path"), str):
            records.append((recorded["path"], recorded.get("size")))
    if not records:
        recorded = (read_json(directory / PROJECT_NAME) or {}).get("source")
        if isinstance(recorded, str):
            records.append((recorded, None))
    if not records:
        return None
    return any(_same_song(path, size, source) for path, size in records)


def song_dir(output_root: Path, source: Path) -> Path:
    """この曲の保存先フォルダ。同じ名前の別の曲があれば「曲名 (2)」のように分ける。"""
    base = safe_name(source.stem)
    free, missing = None, 0
    for i in range(1, MAX_SAME_NAME + 1):
        directory = output_root / (base if i == 1 else f"{base} ({i})")
        if not directory.is_dir():
            free = free or directory
            missing += 1
            if missing >= _MAX_GAP:
                break
            continue
        missing = 0
        owner = _owner(directory, source)
        if owner:
            return directory
        if owner is None:
            free = free or directory
    return free or output_root / f"{base} ({MAX_SAME_NAME})"


def stem_dir(output_root: Path, source: Path, mode: SeparationMode) -> Path:
    return song_dir(output_root, source) / mode.value


def stem_path(output_root: Path, source: Path, mode: SeparationMode, stem: str) -> Path:
    directory = stem_dir(output_root, source, mode)
    return directory / f"{directory.parent.name}_{stem}.wav"


@dataclass(frozen=True)
class StemSet:
    directory: Path
    paths: dict[str, Path]
    mode: SeparationMode


def _source_fingerprint(source: Path) -> dict:
    st = source.stat()
    return {"path": str(source.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


_write_lock = threading.Lock()  # 中止した処理と次の処理が、同時に同じ場所へ書かないように


def write_stems(
    output_root: Path, source: Path, mode: SeparationMode, result: SeparationResult, model: str
) -> StemSet:
    with _write_lock:
        directory = stem_dir(output_root, source, mode)
        # 書き直しの途中で失敗しても再利用されないよう、先に古い manifest を消す
        (directory / MANIFEST_NAME).unlink(missing_ok=True)
        paths = {}
        for name in STEM_NAMES:
            paths[name] = save_wav(
                directory / f"{directory.parent.name}_{name}.wav",
                result.stems[name],
                result.samplerate,
            )
        manifest = {
            "version": MANIFEST_VERSION,
            "source": _source_fingerprint(source),
            "mode": mode.value,
            "model": model,
            "samplerate": result.samplerate,
            "device": result.device,
            "stems": {name: p.name for name, p in paths.items()},
        }
        # manifest は最後に書く。途中で落ちたときに不完全なステムを再利用しないため。
        (directory / MANIFEST_NAME).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return StemSet(directory, paths, mode)


def find_existing(output_root: Path, source: Path, mode: SeparationMode) -> StemSet | None:
    """S-08: 同じ曲・同じモードの完全なステムがあれば返す。"""
    try:
        fingerprint = _source_fingerprint(source)
    except OSError:  # 元の曲が移動・削除された
        return None
    directory = stem_dir(output_root, source, mode)
    manifest = read_json(directory / MANIFEST_NAME)
    if manifest is None:
        return None
    if manifest.get("version") != MANIFEST_VERSION or manifest.get("mode") != mode.value:
        return None
    if manifest.get("source") != fingerprint:
        return None
    stems = manifest.get("stems")
    if not isinstance(stems, dict) or set(stems) != set(STEM_NAMES):
        return None
    paths = {name: directory / str(fname) for name, fname in stems.items()}
    if not all(p.is_file() for p in paths.values()):
        return None
    return StemSet(directory, paths, mode)
