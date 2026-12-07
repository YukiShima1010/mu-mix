"""macOS 用アイコン ``docs/icons/mu-mix.icns`` を、各サイズの PNG から作る。

    uv run python scripts/make_icns.py

ICNS は「種類 4 文字 + 長さ + PNG」を並べただけの形式なので、macOS 以外でも作れる。
"""

from __future__ import annotations

import struct
from pathlib import Path

ICONS = Path(__file__).resolve().parent.parent / "docs" / "icons"
# (種類, ピクセル数)。ic11〜ic14 と ic10 は Retina（@2x）用
ENTRIES = [
    (b"icp4", 16),
    (b"icp5", 32),
    (b"ic11", 32),
    (b"ic12", 64),
    (b"ic07", 128),
    (b"ic13", 256),
    (b"ic08", 256),
    (b"ic14", 512),
    (b"ic09", 512),
    (b"ic10", 1024),
]


def build() -> bytes:
    body = b""
    for kind, size in ENTRIES:
        png = (ICONS / f"mu-mix-icon-{size}.png").read_bytes()
        body += kind + struct.pack(">I", len(png) + 8) + png
    return b"icns" + struct.pack(">I", len(body) + 8) + body


if __name__ == "__main__":
    out = ICONS / "mu-mix.icns"
    out.write_bytes(build())
    print(f"saved {out}")
