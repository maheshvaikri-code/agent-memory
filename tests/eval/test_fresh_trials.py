import pytest

from agent_memory.retrieval.confirm import Policy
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


# -- the guard against a confirmer that scores nothing (no model, no dev worlds) -------------------

class _FailingConfirmer:
    load_seconds = 0.0

    def scores(self, task, texts):
        raise OSError("model could not be loaded")


class _FixedConfirmer:
    load_seconds = 0.1

    def scores(self, task, texts):
        return [0.0 for _ in texts]


def _fail_open_run_dev(tasks, built, confirmer, policy):
    """Stands in for run_dev: like the retriever, it swallows a confirmer error and carries on."""
    if confirmer is not None:
        try:
            confirmer.scores("a task", ["a candidate"])
        except Exception:
            pass
    return dict(hits=1, total=1, noise_tokens=1.0, noise_records=1.0, clean=0, empty=0, leaks=0, missed=[])


def test_sweep_raises_when_the_confirmer_scored_nothing(monkeypatch):
    monkeypatch.setattr(trials, "run_dev", _fail_open_run_dev)
    with pytest.raises(RuntimeError, match="scored nothing"):
        trials.sweep(_FailingConfirmer(), tasks=[], built={})


def test_sweep_runs_the_whole_grid_when_the_confirmer_scores(monkeypatch):
    monkeypatch.setattr(trials, "run_dev", _fail_open_run_dev)
    rows, _ = trials.sweep(_FixedConfirmer(), tasks=[], built={})
    assert len(rows) == 96


class _FakeMemory:
    def __init__(self):
        self.confirmer = None

    def attach_confirmer(self, confirmer, policy):
        self.confirmer = confirmer


class _FakeService:
    def __init__(self, memory):
        self.memory = memory

    def recall(self, task, files, max_tokens=0):
        if self.memory.confirmer is not None:
            try:
                self.memory.confirmer.scores(task, ["a candidate"])
            except Exception:
                pass                     # the retriever fails open


class _FakeWorld:
    def __init__(self):
        self.memory = _FakeMemory()
        self.service = _FakeService(self.memory)


class _FakeTask:
    world, task, files = "w", "do it", []


def test_latency_raises_when_the_confirmer_scored_nothing():
    class Warm(_FailingConfirmer):
        def __init__(self):
            self.calls = 0

        def scores(self, task, texts):
            self.calls += 1
            if self.calls == 1:           # the warm-up works, the recalls then fail
                return [0.0]
            raise OSError("gone")

    with pytest.raises(RuntimeError, match="scored nothing"):
        trials.latency(Warm(), Policy(tau=0.0), [_FakeTask()], {"w": _FakeWorld()})


def test_latency_reports_figures_when_the_confirmer_scores():
    out = trials.latency(_FixedConfirmer(), Policy(tau=0.0), [_FakeTask()] * 3, {"w": _FakeWorld()})
    assert out["median_ms"] >= 0 and out["load_seconds"] == 0.1
