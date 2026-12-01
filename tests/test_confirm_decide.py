from agent_memory.retrieval.confirm import CachedConfirmer, Confirmer, Policy, decide

A, B, C = ("convention", "a"), ("convention", "b"), ("convention", "c")


def test_a_candidate_below_tau_is_dropped():
    assert decide(Policy(tau=1.0), {A: 3.0, B: 0.5}, set()) == {A}


def test_a_score_equal_to_tau_is_kept():
    assert decide(Policy(tau=1.0), {A: 1.0}, set()) == {A}


def test_nothing_scored_keeps_nothing():
    assert decide(Policy(tau=0.0), {}, set()) == set()


def test_abstains_when_no_candidate_reaches_tau_top():
    assert decide(Policy(tau=-100.0, tau_top=2.0), {A: 1.9, B: -1.0}, set()) == set()


def test_does_not_abstain_when_one_candidate_reaches_tau_top():
    assert decide(Policy(tau=-100.0, tau_top=2.0), {A: 2.0, B: -1.0}, set()) == {A, B}


def test_tau_top_none_never_abstains():
    assert decide(Policy(tau=5.0), {A: 1.0}, set()) == set()      # dropped by tau, not by a gate
    assert decide(Policy(tau=-100.0), {A: -50.0}, set()) == {A}


def test_strong_evidence_is_exempt_from_tau_when_asked():
    policy = Policy(tau=2.0, exempt_strong=True)
    assert decide(policy, {A: 0.0, B: 0.0}, {A}) == {A}


def test_strong_evidence_is_not_exempt_by_default():
    assert decide(Policy(tau=2.0), {A: 0.0}, {A}) == set()


def test_strong_evidence_does_not_escape_the_tau_top_gate():
    policy = Policy(tau=2.0, tau_top=3.0, exempt_strong=True)
    assert decide(policy, {A: 0.0, B: 1.0}, {A}) == set()


class Counting(Confirmer):
    def __init__(self):
        self.seen = []

    def scores(self, task, texts):
        self.seen.append((task, list(texts)))
        return [float(len(t)) for t in texts]


def test_cached_confirmer_scores_each_pair_once():
    inner = Counting()
    cached = CachedConfirmer(inner)
    assert cached.scores("t", ["aa", "b", "aa"]) == [2.0, 1.0, 2.0]
    assert cached.scores("t", ["b", "ccc"]) == [1.0, 3.0]
    assert inner.seen == [("t", ["aa", "b"]), ("t", ["ccc"])]
    assert cached.calls == 3


def test_cached_confirmer_keys_on_the_task_too():
    inner = Counting()
    cached = CachedConfirmer(inner)
    cached.scores("one", ["x"])
    cached.scores("two", ["x"])
    assert len(inner.seen) == 2


def test_the_base_confirmer_is_abstract():
    import pytest
    with pytest.raises(NotImplementedError):
        Confirmer().scores("t", ["x"])
