"""配布版のビルドで使うアイコンが、拡張子どおりの形式であること。"""

import struct
from pathlib import Path

ICONS = Path(__file__).resolve().parent.parent / "docs" / "icons"


def test_icns_is_real_icns_with_large_images():
    data = (ICONS / "mu-mix.icns").read_bytes()
    assert data[:4] == b"icns"
    assert struct.unpack(">I", data[4:8])[0] == len(data)
    kinds, i = [], 8
    while i < len(data):
        kind, length = data[i : i + 4], struct.unpack(">I", data[i + 4 : i + 8])[0]
        assert length > 8 and data[i + 8 : i + 12] == b"\x89PNG"
        kinds.append(kind)
        i += length
    assert i == len(data)
    assert {b"ic07", b"ic08", b"ic09", b"ic10"} <= set(kinds)


def test_ico_is_real_ico():
    assert (ICONS / "mu-mix.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"
