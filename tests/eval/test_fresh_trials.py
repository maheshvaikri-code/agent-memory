from tests.eval.bench2 import trials


def row(tau, tau_top=None, exempt=False, noise=100.0, leaks=0, missed=(), hits=10):
    return dict(policy=dict(tau=tau, tau_top=tau_top, exempt_strong=exempt), noise_tokens=noise,
                leaks=leaks, missed=[list(m) for m in missed], hits=hits, total=10)


BASE = dict(noise_tokens=500.0, missed=[["w", "t1", "k1"]], hits=9, total=10, leaks=0)


def test_the_largest_noise_cut_wins():
    chosen = trials.select([row(0.0, noise=300.0), row(2.0, noise=200.0)], BASE)
    assert chosen["policy"]["tau"] == 2.0


def test_a_row_that_loses_a_record_the_baseline_kept_is_not_eligible():
    losing = row(4.0, noise=50.0, missed=[("w", "t1", "k1"), ("w", "t2", "k2")])
    assert trials.select([losing, row(0.0, noise=300.0)], BASE)["policy"]["tau"] == 0.0


def test_a_row_that_misses_only_what_the_baseline_missed_is_eligible():
    same = row(2.0, noise=100.0, missed=[("w", "t1", "k1")])
    assert trials.select([same], BASE) is same


def test_a_row_with_a_leak_is_not_eligible():
    assert trials.select([row(2.0, noise=10.0, leaks=1)], BASE) is None


def test_no_eligible_row_gives_none():
    assert trials.select([row(2.0, missed=[("w", "t2", "k2")])], BASE) is None
    assert trials.select([], BASE) is None


def test_ties_go_to_the_higher_tau_then_higher_tau_top_then_no_exemption():
    a = row(0.0, noise=100.0)
    b = row(2.0, noise=100.0)
    assert trials.select([a, b], BASE) is b
    c, d = row(2.0, tau_top=0.0, noise=100.0), row(2.0, tau_top=None, noise=100.0)
    assert trials.select([d, c], BASE) is c
    e, f = row(2.0, exempt=True, noise=100.0), row(2.0, exempt=False, noise=100.0)
    assert trials.select([e, f], BASE) is f


def test_the_grid_is_the_pre_registered_one():
    assert trials.TAUS == (-100.0, -8.0, -6.0, -4.0, -2.0, 0.0, 2.0, 4.0)
    assert trials.TAU_TOPS == (None, -4.0, -2.0, 0.0, 2.0, 4.0)
    assert trials.EXEMPT == (False, True)
    assert len(list(trials.settings())) == 96
