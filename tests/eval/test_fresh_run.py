"""Loader and runner checks for the fresh split, on a tiny throwaway world."""
import json

import pytest

from tests.eval.bench import judge
from tests.eval.bench2 import data, run

TINY_WORLD = {
    "files": {"app/a.py": "x = 1\n"},
    "records": [
        {"key": "log-rule", "kind": "convention",
         "fields": {"category": "logging", "rule": "use structlog with a request id",
                    "enforced_by": "manual", "exceptions": ""}},
    ],
}
TINY_TASKS = {"tasks": [
    {"world": "embedded", "task": "add request ids to the logs", "files": [],
     "relevant": ["log-rule"], "acceptable": []},
    {"world": "embedded", "task": "rename the release notes heading", "files": [],
     "relevant": [], "acceptable": []},
]}


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    (tmp_path / "worlds").mkdir()
    (tmp_path / "tasks").mkdir()
    (tmp_path / "worlds" / "embedded.json").write_text(json.dumps(TINY_WORLD), encoding="utf-8")
    (tmp_path / "tasks" / "test-embedded.json").write_text(json.dumps(TINY_TASKS), encoding="utf-8")
    monkeypatch.setattr(data, "WORLD_DIR", tmp_path / "worlds")
    monkeypatch.setattr(data, "TASK_DIR", tmp_path / "tasks")
    monkeypatch.setattr(data, "RUNS", tmp_path / "runs")
    return tmp_path


def test_present_lists_only_worlds_that_exist(tiny):
    assert data.present() == ["embedded"]


def test_loaders_read_the_configured_directories(tiny):
    assert data.load_world("embedded").records[0].key == "log-rule"
    tasks = data.load_tasks()
    assert [t.empty for t in tasks] == [False, True]


def test_run_split_scores_each_task_on_a_built_world(tiny):
    results = run.run_split()
    assert [r.empty for r in results] == [False, True]
    assert all(isinstance(r, judge.TaskResult) for r in results)
    assert sum(len(r.leaks) for r in results) == 0


def test_table_reports_counts_and_intervals():
    text = run.table(judge.Summary(tasks=10, empty_tasks=3, relevant_total=7, relevant_hits=6,
                                   noise_records=4, noise_tokens=400, clean=2, leaks=0))
    assert "tasks 10 (empty 3)" in text and "(6/7)" in text and "(2/3)" in text
    assert "95% CI" in text and "leaks  0" in text


def test_save_refuses_to_overwrite_an_existing_run(tiny, monkeypatch, capsys):
    monkeypatch.setattr(run, "run_split", lambda: [])
    (data.RUNS).mkdir()
    (data.RUNS / "test-baseline.json").write_text("{}", encoding="utf-8")
    assert run.main(["--label", "baseline", "--save"]) == 2
    assert "refusing to overwrite" in capsys.readouterr().err
    assert (data.RUNS / "test-baseline.json").read_text(encoding="utf-8") == "{}"


def test_save_writes_a_run_file(tiny, monkeypatch, capsys):
    monkeypatch.setattr(run, "run_split", lambda: [])
    assert run.main(["--label", "x", "--save"]) == 0
    saved = json.loads((data.RUNS / "test-x.json").read_text(encoding="utf-8"))
    assert saved["label"] == "x" and saved["summary"]["tasks"] == 0 and saved["tasks"] == []


def test_unknown_option_exits_2(capsys):
    assert run.main(["--nonsense"]) == 2
