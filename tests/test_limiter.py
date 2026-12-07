import numpy as np

from mu_mix.audio.limiter import CEILING, Limiter

SR = 44100


def test_quiet_signal_untouched():
    lim = Limiter(SR)
    x = np.full((2, 512), 0.3, np.float32)
    np.testing.assert_allclose(lim.process(x), x)


def test_loud_signal_is_limited():
    lim = Limiter(SR)
    x = (3.0 * np.sin(np.linspace(0, 200, 512 * 20))).astype(np.float32)[None].repeat(2, 0)
    out = np.concatenate([lim.process(x[:, i : i + 512]) for i in range(0, x.shape[1], 512)], 1)
    assert np.abs(out).max() <= 1.0
    # 最初のブロック以降は天井以下
    assert np.abs(out[:, 512:]).max() <= CEILING + 1e-5


def test_release_returns_to_unity():
    lim = Limiter(SR)
    lim.process(np.full((2, 512), 2.0, np.float32))
    assert lim.gain < 0.5
    for _ in range(int(SR * 2 / 512)):
        lim.process(np.full((2, 512), 0.1, np.float32))
    assert lim.gain > 0.99
