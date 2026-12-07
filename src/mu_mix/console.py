"""コマンドの文字出力を、どの OS のコンソールでも落ちないようにする。"""

from __future__ import annotations

import sys


def make_output_safe() -> None:
    """日本語や記号の出力でコマンドが落ちたり、全部 ``?`` になったりしないようにする。

    Windows で出力をファイルやパイプに流すと、OS の言語の文字コードになる。
    - 日本語を表せない文字コード（英語版の cp1252 など）なら UTF-8 に切り替える
    - 日本語は表せる（cp932）が一部の記号が無い場合は、その文字だけ ``?`` にする
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            "日本語".encode(stream.encoding or "ascii")
        except (UnicodeEncodeError, LookupError):
            reconfigure(encoding="utf-8", errors="replace")
        else:
            reconfigure(errors="replace")
