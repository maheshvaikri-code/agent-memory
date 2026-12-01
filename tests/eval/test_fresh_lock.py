"""The fresh split is locked: an edit shows up here and must be argued for in review."""
import hashlib

from tests.eval.bench2 import data

DEFINITION = ["worlds/embedded.json", "worlds/gameserver.json", "worlds/compiler.json", "data.py"]


def _digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _lock(path):
    return dict(line.split()[::-1] for line in path.read_text().splitlines() if line.strip())


def test_fresh_tasks_are_unchanged():
    lock = data.BENCH2 / "test.sha256"
    assert lock.exists(), "tests/eval/bench2/test.sha256 is missing"
    expected = _lock(lock)
    files = sorted(data.TASK_DIR.glob("test-*.json"))
    assert sorted(expected) == [p.name for p in files]
    for path in files:
        assert _digest(path) == expected[path.name], f"{path.name} changed after it was locked"


def test_fresh_worlds_and_loader_are_unchanged():
    lock = data.BENCH2 / "bench2.sha256"
    assert lock.exists(), "tests/eval/bench2/bench2.sha256 is missing"
    expected = _lock(lock)
    assert sorted(expected) == sorted(DEFINITION)
    for name in DEFINITION:
        assert _digest(data.BENCH2 / name) == expected[name], f"{name} changed after it was locked"
