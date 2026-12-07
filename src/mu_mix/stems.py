"""ステムの保存と再利用（E-01〜E-03, S-08）。

保存先: ``<出力先>/<曲名>/<fast|hq>/<曲名>_<パート名>.wav``
同じフォルダに ``manifest.json`` を置き、元ファイルが変わっていなければ再利用する。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from mu_mix.audio.io import save_wav
from mu_mix.separation.base import STEM_NAMES, SeparationMode, SeparationResult

MANIFEST_NAME = "manifest.json"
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


def stem_dir(output_root: Path, source: Path, mode: SeparationMode) -> Path:
    return output_root / safe_name(source.stem) / mode.value


def stem_path(output_root: Path, source: Path, mode: SeparationMode, stem: str) -> Path:
    song = safe_name(source.stem)
    return stem_dir(output_root, source, mode) / f"{song}_{stem}.wav"


@dataclass(frozen=True)
class StemSet:
    directory: Path
    paths: dict[str, Path]
    mode: SeparationMode


def _source_fingerprint(source: Path) -> dict:
    st = source.stat()
    return {"path": str(source.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def write_stems(
    output_root: Path, source: Path, mode: SeparationMode, result: SeparationResult, model: str
) -> StemSet:
    directory = stem_dir(output_root, source, mode)
    paths = {}
    for name in STEM_NAMES:
        paths[name] = save_wav(
            stem_path(output_root, source, mode, name), result.stems[name], result.samplerate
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
    directory = stem_dir(output_root, source, mode)
    manifest_path = directory / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if manifest.get("version") != MANIFEST_VERSION or manifest.get("mode") != mode.value:
        return None
    if manifest.get("source") != _source_fingerprint(source):
        return None
    paths = {name: directory / fname for name, fname in manifest.get("stems", {}).items()}
    if set(paths) != set(STEM_NAMES) or not all(p.is_file() for p in paths.values()):
        return None
    return StemSet(directory, paths, mode)
