import logging
from types import SimpleNamespace

import pytest

from agent_memory import AgentMemory
from agent_memory.retrieval.confirm import Confirmer, Policy


class Table(Confirmer):
    """Scores by substring lookup on the record text; unknown texts get `default`."""

    def __init__(self, table, default=-10.0):
        self.table, self.default, self.calls = table, default, 0

    def scores(self, task, texts):
        self.calls += 1
        return [next((v for key, v in self.table.items() if key in t), self.default) for t in texts]


class Boom(Confirmer):
    def scores(self, task, texts):
        raise RuntimeError("model missing")


class Short(Confirmer):
    def scores(self, task, texts):
        return [1.0]


@pytest.fixture
def repo(tmp_path):
    for rel in ("services/payments/webhook.py", "services/notifications/email.py"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("def run():\n    pass\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def memory(repo):
    m = AgentMemory("t", repo_root=str(repo))
    storm_id = m.bugs.add_pattern("webhook_storm", "unbounded retry on external webhook")
    m.anchor(storm_id, "services/payments/webhook.py")
    m.storm = SimpleNamespace(id=storm_id, ref=("bug_pattern", storm_id))
    m.email = m.remember("bug_pattern", {"name": "email_dup",
                                         "signature": "retry of email send delivers duplicates"},
                         anchors=["services/notifications/email.py"])
    m.pin = m.remember("convention", {"category": "security", "rule": "never log secrets",
                                         "enforced_by": "manual", "exceptions": ""},
                          priority="must", scope=["*"])
    return m


QUERY = "add retry logic to the payment webhook and email sender"


def ids(result):
    return [i.record.id for i in result.items]


def test_nothing_attached_is_the_old_behaviour_and_a_permissive_policy_matches_it(memory):
    before = memory.recall(task=QUERY).to_dict()
    memory.attach_confirmer(Table({}), Policy(tau=-1e9))
    assert memory.recall(task=QUERY).to_dict() == before
    memory.attach_confirmer(None, None)
    assert memory.recall(task=QUERY).to_dict() == before


def test_a_candidate_below_tau_is_dropped_and_the_rest_keep_their_order(memory):
    base = ids(memory.recall(task=QUERY))
    assert memory.storm.id in base and memory.email.id in base
    memory.attach_confirmer(Table({"webhook": 5.0, "email": 0.0}), Policy(tau=1.0))
    kept = ids(memory.recall(task=QUERY))
    assert memory.storm.id in kept and memory.email.id not in kept
    assert kept == [i for i in base if i in kept]


def test_pinned_records_survive_a_gate_that_drops_everything_else(memory):
    memory.attach_confirmer(Table({}), Policy(tau=-1e9, tau_top=100.0))
    kept = ids(memory.recall(task=QUERY))
    assert kept == [memory.pin.id]


def test_strong_evidence_is_exempt_from_tau_when_asked(memory):
    retriever = memory._retriever
    ranking = retriever._rank(QUERY, [], None)
    assert ranking.strong(memory.storm.ref), "fixture must give the storm record strong evidence"
    memory.attach_confirmer(Table({}), Policy(tau=1.0, exempt_strong=True))
    assert memory.storm.id in ids(memory.recall(task=QUERY))
    memory.attach_confirmer(Table({}), Policy(tau=1.0, exempt_strong=False))
    assert memory.storm.id not in ids(memory.recall(task=QUERY))


def test_a_failing_confirmer_leaves_recall_unfiltered_and_warns_once(memory, caplog):
    before = memory.recall(task=QUERY).to_dict()
    memory.attach_confirmer(Boom(), Policy(tau=0.0))
    with caplog.at_level(logging.WARNING):
        assert memory.recall(task=QUERY).to_dict() == before
        assert memory.recall(task=QUERY).to_dict() == before
    assert len([r for r in caplog.records if "confirmer" in r.getMessage()]) == 1


def test_a_score_list_of_the_wrong_length_is_treated_as_a_failure(memory, caplog):
    before = memory.recall(task=QUERY).to_dict()
    memory.attach_confirmer(Short(), Policy(tau=0.0))
    with caplog.at_level(logging.WARNING):
        assert memory.recall(task=QUERY).to_dict() == before
    assert any("confirmer" in r.getMessage() for r in caplog.records)


def test_a_task_with_no_text_is_never_scored(memory):
    table = Table({})
    memory.attach_confirmer(table, Policy(tau=100.0))
    memory.recall(task="", files=["services/payments/webhook.py"])
    assert table.calls == 0


def test_the_ranking_exposes_a_strong_lookup_even_without_a_confirmer(memory):
    ranking = memory._retriever._rank(QUERY, [], None)
    assert callable(ranking.strong)
