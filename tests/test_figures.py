import pytest

from analysis.figures import _ticks


@pytest.mark.parametrize("lo,hi,n", [(0, 0.000495 * 1.1, 5), (0, 802.03, 4), (-0.07, 0.17, 4), (0, 1, 5), (0, 0.3, 3)])
def test_ticks_cover_the_data(lo, hi, n):
    t = _ticks(lo, hi, n)
    assert t[0] <= lo + 1e-12 and t[-1] >= hi - 1e-12 and 2 <= len(t) <= n + 3
