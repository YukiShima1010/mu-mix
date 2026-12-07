import io
import sys

import pytest

from mu_mix.console import make_output_safe


@pytest.mark.parametrize(("encoding", "expected"), [("cp1252", "utf-8"), ("cp932", "cp932")])
def test_output_never_fails(monkeypatch, encoding, expected):
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding=encoding)
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding=encoding))
    make_output_safe()
    print("分離中 ░ 50%")
    stream.flush()
    assert stream.encoding == expected
    assert "分離中" in raw.getvalue().decode(expected)
