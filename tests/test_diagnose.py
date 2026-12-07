from mu_mix import diagnose


def test_quick_report(capsys):
    assert diagnose.main(["--quick", "--no-sound"]) == 0
    out = capsys.readouterr().out
    assert "mu-mix 診断結果" in out
    assert "PyTorch" in out and "MPS" in out
    assert "コピーして" in out
