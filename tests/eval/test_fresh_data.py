"""Structure checks for the fresh split's worlds and tasks. None of these call recall."""
import pytest

from agent_memory.record import KINDS
from agent_memory.retrieval.tokenize import tokenize

from tests.eval.bench import model
from tests.eval.bench.build import build_world
from tests.eval.bench2 import data

PRESENT = data.present()
GENERIC = ["process", "handle", "document", "runner", "export", "import", "set", "write",
           "error", "test", "config", "log", "schema", "update", "migrate", "queue"]
TASK_RANGE = (62, 72)


@pytest.fixture(scope="module")
def worlds():
    return {name: data.load_world(name) for name in PRESENT}


@pytest.mark.parametrize("name", PRESENT)
def test_world_size_and_shape(worlds, name):
    w = worlds[name]
    kinds = {r.kind for r in w.records}
    assert 80 <= len(w.records) <= 110, len(w.records)
    assert len(kinds) >= 12, sorted(kinds)
    assert 12 <= len(w.files) <= 25, len(w.files)
    assert len(w.inactive) >= 6, "needs at least six superseded or retracted records"
    assert sum(1 for r in w.records if r.links) >= 8
    assert 1 <= len(w.pinned) <= 2
    assert sum(1 for r in w.records if r.anchors) >= 15
    scoped = sum(1 for r in w.records if r.anchors or r.scope or KINDS[r.kind].scope_field)
    assert scoped >= 0.4 * len(w.records), scoped


@pytest.mark.parametrize("name", PRESENT)
def test_world_builds_without_merges(worlds, name, tmp_path):
    built = build_world(worlds[name], tmp_path)
    assert len(built.ids) == len(worlds[name].records)
    getattr(built.memory, "close", lambda: None)()


@pytest.mark.parametrize("name", PRESENT)
def test_world_texts_are_not_near_duplicates(worlds, name):
    seen = {}
    for r in worlds[name].records:
        text = " ".join(str(v) for v in r.fields.values()).lower()
        assert text not in seen, f"{r.key} repeats {seen[text]}"
        seen[text] = r.key


def test_generic_words_recur_across_worlds(worlds):
    """The worlds must share ordinary vocabulary, or document frequency means nothing."""
    if set(worlds) != set(data.WORLDS):
        pytest.skip("needs all three worlds")
    stems = {t[0] for t in (tokenize(word) for word in GENERIC) if t}
    reused = 0
    for stem in stems:
        in_worlds = 0
        for w in worlds.values():
            hits = sum(1 for r in w.records
                       if stem in tokenize(" ".join(str(v) for v in r.fields.values())))
            in_worlds += hits >= 2
        reused += in_worlds >= 2
    assert reused >= 10, f"only {reused} of {len(stems)} generic words recur in two worlds"


@pytest.fixture(scope="module")
def tasks():
    return data.load_tasks()


@pytest.mark.parametrize("name", PRESENT)
def test_task_set_shape(tasks, name):
    mine = [t for t in tasks if t.world == name]
    assert TASK_RANGE[0] <= len(mine) <= TASK_RANGE[1], len(mine)
    empty = sum(1 for t in mine if t.empty)
    assert 0.28 <= empty / len(mine) <= 0.40, f"{empty}/{len(mine)} empty"
    for t in mine:
        if not t.empty:
            assert 1 <= len(t.relevant) <= 4, t
        assert len(t.acceptable) <= 6, t
    assert sum(1 for t in mine if t.files) >= 0.5 * len(mine)
    texts = [t.task.strip().lower() for t in mine if t.task.strip()]
    assert len(set(texts)) == len(texts), "duplicate task text"


def test_no_task_text_repeats_the_old_splits(tasks):
    old = {t.task.strip().lower() for split in model.SPLITS for t in model.load_tasks(split)
           if t.task.strip()}
    mine = {t.task.strip().lower() for t in tasks if t.task.strip()}
    assert not old & mine
