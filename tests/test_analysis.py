import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from analyze import holm, paired_bootstrap  # noqa: E402


def test_holm_matches_hand_computation():
    adj = holm(np.array([0.01, 0.04, 0.03]))
    assert np.allclose(adj, [0.03, 0.06, 0.06])


def test_paired_bootstrap_null_and_effect():
    rng = np.random.default_rng(0)
    a = rng.normal(0, 1, 400)
    _, lo, hi, _ = paired_bootstrap(a, a + rng.normal(0, 0.01, 400))
    assert lo < 0 < hi
    m, lo, hi, p = paired_bootstrap(a - 0.3, a + rng.normal(0, 0.5, 400))
    assert hi < 0 and p < 0.01
