"""コマンドの文字出力を、どの OS のコンソールでも落ちないようにする。"""

from __future__ import annotations

import sys


def make_output_safe() -> None:
    """表示できない文字は ``?`` に置き換える。

    日本語 Windows では、出力をファイルやパイプに流すと cp932 になり、
    進捗バーの記号などで UnicodeEncodeError になるのを防ぐ。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
