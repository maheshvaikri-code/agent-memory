# Recall confirmer and fresh locked split: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fresh, blind-written, checksum-locked recall benchmark split and baseline it (Phase A, Tasks 1-5), then prototype an optional cross-encoder confirmer, choose its setting on dev by a pre-registered rule, and judge it once on the fresh split (Phase B, Tasks 6-12).

**Architecture:** Phase A adds `tests/eval/bench2/` beside `tests/eval/bench/`, reusing that package's parser, builder, judge and statistics unchanged (they are checksum-locked). Phase B adds `src/agent_memory/retrieval/confirm.py` (a `Confirmer`, a `Policy`, a pure `decide`, a lazy `CrossEncoderConfirmer`), one seam in `Retriever.recall`, and `AgentMemory.attach_confirmer`. Nothing is attached by default, so every shipped surface is unchanged.

**Tech Stack:** Python 3.12, pytest, `sentence-transformers` 5.1.2 (optional extra `confirm`), cached models `cross-encoder/ms-marco-MiniLM-L-6-v2` and `BAAI/bge-reranker-base`.

**Spec:** `docs/superpowers/specs/2026-11-26-recall-confirmer-design.md`. Read it first; it is the authority where this plan is silent or conflicts.

## Global Constraints

- Git author is `mahesh.vaikri.ai@gmail.com` (user.name "Mahesh VAIKRI"). **No `Co-Authored-By` trailer and no attribution line of any kind on any commit.** Never push; never touch remotes or git config. Do not create branches unless the task says so.
- Tests: `python -m pytest tests -q -p no:cacheprovider`. Eval scorecard: `PYTHONPATH=src python -m tests.eval.run --service`. Timing tests can flake under load on this laptop; re-run a failing test alone before treating it as a failure.
- Working-tree source files are CRLF (committed blobs LF); new files you create are LF. Preserve each existing file's line endings. Use the Write tool for large files, not multi-heredoc shell commands.
- Locked and unchanged, always: everything listed in `tests/eval/bench/bench.sha256`, `tests/eval/bench/tasks/test.sha256`, the old worlds and task files, `tests/eval/bench/runs/`, and the in-sample scenario, world, held-out, harness and runner files. If a test says one changed, you changed something you must not.
- **Phase A changes no file under `src/`.**
- The model-backed measurements use only the local Hugging Face cache (set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` in the harness, never inside library code).
- `tests/eval/bench/arms.py` is stale against `main`'s retriever (it patches `classify` and `_rank(..., symbol_text)`, which exist only on `experiment/recall-levers`). Do not run it and do not build on it.
- The fresh split is run with the confirmer exactly once (Task 11). The unchanged retriever is run on it exactly once (Task 5). `--save` refuses to overwrite either; do not pass `--force`.

## Branches

Phase A (Tasks 1-5) continues on the current branch `spec/recall-confirmer`, which already holds the spec; its PR carries the spec, this plan, the split and the baseline. **Stop after Task 5** for the user's push and merge. Phase B (Tasks 6-12) starts from the updated `main` on a new branch `feature/recall-confirmer`, created by the controller, not by an implementer.

## Review Focus

Failure modes the spec implies that no single task's tests would otherwise exercise, most likely first:

1. **A confirmer that fails must not fail recall.** A load error, an exception, or a score list of the wrong length gives the unfiltered result and one warning. (Task 7)
2. **A task with no text** (files only) has nothing to compare: it is never filtered and the confirmer is never called. (Task 7)
3. **Pinned items survive abstention.** `must`/scope-`*` records are returned even when every other candidate is dropped. (Task 7)
4. **The default path is untouched:** with nothing attached, recall is byte-identical to today's, and importing the confirm module imports neither `sentence_transformers` nor `torch`. (Tasks 7, 8)
5. **Labels honest in the fresh split:** an "empty" task must really need no stored record, and a `relevant` label must be something a competent engineer would want shown. A mislabel silently moves the benchmark. (Tasks 2-4 reviews)

---

## PHASE A: the fresh split

### Task 1: scaffolding for `tests/eval/bench2/`

**Files:**
- Create: `tests/eval/bench2/__init__.py` (empty), `tests/eval/bench2/data.py`, `tests/eval/bench2/run.py`, `tests/eval/bench2/AUTHORING.md`
- Create: `tests/eval/test_fresh_data.py`, `tests/eval/test_fresh_run.py`

**Interfaces:**
- Produces `tests.eval.bench2.data`: `WORLDS = ("embedded", "gameserver", "compiler")`, `WORLD_DIR`, `TASK_DIR`, `RUNS` (Paths under `tests/eval/bench2/`), `present() -> List[str]`, `load_world(name) -> model.World`, `load_tasks() -> List[model.Task]` (all tasks from `tasks/test-<world>.json`).
- Produces `tests.eval.bench2.run`: `run_split() -> List[judge.TaskResult]`, `table(summary) -> str`, `main(argv=None) -> int` with `--label NAME`, `--save`, `--force`.
- Consumes `tests.eval.bench.model` (`parse_world`, `parse_tasks`, `World`, `Task`), `tests.eval.bench.build.build_world`, `tests.eval.bench.judge` (`judge`, `summarise`, `TaskResult`, `Summary`), `tests.eval.bench.stats.wilson`. Those files are locked: import them, never edit them.

- [ ] **Step 1: Write `tests/eval/test_fresh_run.py` (failing)**

```python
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `python -m pytest tests/eval/test_fresh_run.py -q -p no:cacheprovider`
Expected: collection error, `ModuleNotFoundError: No module named 'tests.eval.bench2'`.

- [ ] **Step 3: Write `tests/eval/bench2/__init__.py` (empty) and `tests/eval/bench2/data.py`**

```python
"""Data access for the fresh split: its own worlds and tasks, read with the parser of tests/eval/bench."""
import json
from pathlib import Path
from typing import List

from tests.eval.bench import model

BENCH2 = Path(__file__).parent
WORLD_DIR = BENCH2 / "worlds"
TASK_DIR = BENCH2 / "tasks"
RUNS = BENCH2 / "runs"
WORLDS = ("embedded", "gameserver", "compiler")


def present() -> List[str]:
    return [w for w in WORLDS if (WORLD_DIR / f"{w}.json").exists()]


def load_world(name: str) -> model.World:
    path = WORLD_DIR / f"{name}.json"
    return model.parse_world(name, json.loads(path.read_text(encoding="utf-8")))


def load_tasks() -> List[model.Task]:
    worlds = {name: load_world(name) for name in present()}
    tasks: List[model.Task] = []
    for name in WORLDS:
        path = TASK_DIR / f"test-{name}.json"
        if path.exists():
            tasks.extend(model.parse_tasks(json.loads(path.read_text(encoding="utf-8")), worlds))
    return tasks
```

- [ ] **Step 4: Write `tests/eval/bench2/run.py`**

```python
"""Run the fresh split: PYTHONPATH=src python -m tests.eval.bench2.run [options]

  --label NAME   name for the saved run (default "run")
  --save         write tests/eval/bench2/runs/test-<label>.json
  --force        let --save overwrite an existing run file

Every run of the fresh split is protected: --save refuses to replace an existing file.
"""
import dataclasses
import json
import sys
import tempfile
from pathlib import Path
from typing import List

from tests.eval.bench import judge
from tests.eval.bench.build import build_world
from tests.eval.bench.stats import wilson

from . import data


def run_split() -> List[judge.TaskResult]:
    tasks = data.load_tasks()
    results: List[judge.TaskResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in data.present():
            mine = [t for t in tasks if t.world == name]
            if not mine:
                continue
            built = build_world(data.load_world(name), Path(tmp) / name)
            for t in mine:
                prompt = built.service.recall(t.task, t.files, max_tokens=2000)["prompt"]
                results.append(judge.judge(t, prompt, built.key_of, built.world))
            getattr(built.memory, "close", lambda: None)()
    return results


def table(summary: judge.Summary) -> str:
    rlo, rhi = wilson(summary.relevant_hits, summary.relevant_total)
    clo, chi = wilson(summary.clean, summary.empty_tasks)
    return "\n".join([
        f"tasks {summary.tasks} (empty {summary.empty_tasks})",
        f"must-include recall   {summary.recall:.4f}  ({summary.relevant_hits}/{summary.relevant_total})"
        f"  95% CI {rlo:.3f}-{rhi:.3f}",
        f"clean-abstain rate    {summary.clean_rate:.4f}  ({summary.clean}/{summary.empty_tasks})"
        f"  95% CI {clo:.3f}-{chi:.3f}",
        f"noise per task        {summary.noise_per_task:.3f} records, "
        f"{summary.noise_tokens_per_task:.1f} tokens",
        f"superseded/retracted leaks  {summary.leaks}",
    ])


class UsageError(Exception):
    """A bad command line; main() prints it on stderr and exits with code 2."""


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    known = {"--label", "--save", "--force"}
    try:
        for arg in argv:
            if arg.startswith("--") and arg not in known:
                raise UsageError(f"unknown option {arg}")
        label = "run"
        if "--label" in argv:
            at = argv.index("--label") + 1
            if at >= len(argv) or argv[at].startswith("--"):
                raise UsageError("missing value after --label")
            label = argv[at]
        target = data.RUNS / f"test-{label}.json"
        if "--save" in argv and "--force" not in argv and target.exists():
            raise UsageError(f"refusing to overwrite {target}; pass --force to replace it")
    except UsageError as error:
        sys.stderr.write(f"error: {error}\n")
        return 2
    results = run_split()
    summary = judge.summarise(results)
    out = [f"fresh split, label {label}", table(summary)]
    if "--save" in argv:
        data.RUNS.mkdir(exist_ok=True)
        payload = {"label": label, "split": "test", "summary": dataclasses.asdict(summary),
                   "tasks": [dict(world=r.world, task=r.task, empty=r.empty, shown=r.shown,
                                  missed=r.missed, noise=r.noise, noise_tokens=r.noise_tokens,
                                  leaks=r.leaks) for r in results]}
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(payload, indent=1) + "\n")
        out.append(f"saved {target}")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/eval/test_fresh_run.py -q -p no:cacheprovider`
Expected: 7 passed.

- [ ] **Step 6: Write `tests/eval/test_fresh_data.py` (structure checks that skip while no data exists)**

```python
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
```

- [ ] **Step 7: Run the structure checks (no data yet, so they skip) and write `tests/eval/bench2/AUTHORING.md`**

Run: `python -m pytest tests/eval/test_fresh_data.py -q -p no:cacheprovider`
Expected: every parametrized check skipped or deselected for want of data, no failure.

`tests/eval/bench2/AUTHORING.md` is an addendum to `tests/eval/bench/AUTHORING.md` for the authors of Tasks 2-4. It contains no retrieval information:

```markdown
# Authoring the fresh split (addendum)

Read `tests/eval/bench/AUTHORING.md` and `KINDS` in `src/agent_memory/record.py`, and nothing else
about the project. **Do not read** `src/agent_memory/retrieval/`, anything under `tests/eval/bench/`
other than that guide (no worlds, tasks, results or runs), `tests/eval/RESULTS.md`, or any file
named like a benchmark result. Do not call `recall()` or `check()`.

Differences from the guide:

- Paths: `tests/eval/bench2/worlds/<world>.json` and `tests/eval/bench2/tasks/test-<world>.json`.
  There is one split (`test`), no dev file. The guide's "Tasks" section applies to it.
- Task count per world: 62 to 72. Empty tasks: 28% to 40% of them. Non-empty tasks have 1 to 4
  relevant records. At least half the tasks list files.
- World shape: 80 to 110 records, 12 to 25 files, at least 12 kinds, at least 6 superseded or
  retracted records, 8 or more records with `links`, 1 or 2 pinned records, 15 or more with
  `anchors`, and at least 40% of records scoped (anchors, a `scope`, or a kind with a scope field).
- Your only check: `python -m pytest tests/eval/test_fresh_data.py -q -p no:cacheprovider -k <world>`.
  Do not weaken a test. Fix the data until it passes.
- Task wording must not repeat any task in the existing benchmark; you have not seen them, so write
  your own.
```

- [ ] **Step 8: Commit**

```bash
git add tests/eval/bench2 tests/eval/test_fresh_data.py tests/eval/test_fresh_run.py
git commit -m "test: scaffolding for the fresh recall split (loaders, runner, structure checks)"
```

---

### Task 2: the `embedded` world and its tasks (blind authoring)

**Files:**
- Create: `tests/eval/bench2/worlds/embedded.json`, `tests/eval/bench2/tasks/test-embedded.json`

**Interfaces:**
- Consumes `tests/eval/bench2/AUTHORING.md` and `tests/eval/bench/AUTHORING.md` (your only instructions), `KINDS` in `src/agent_memory/record.py`, and the checks in `tests/eval/test_fresh_data.py`.
- Produces the data the later tasks lock and run.

**Blind rule (binding):** read only the two authoring guides and `KINDS`. Do not open `src/agent_memory/retrieval/`, `tests/eval/bench/` (apart from its `AUTHORING.md`), any `RESULTS.md`, or any existing world or task file. Do not call `recall()`. The point is that you cannot tune the data to a retriever.

**World brief:** firmware and fleet management for battery-powered environmental sensors (temperature, humidity, air quality) deployed in buildings. Cover areas such as: bootloader and A/B over-the-air updates, power states and sleep scheduling, BLE provisioning, flash wear and storage layout, telemetry batching and uplink retries, sensor calibration, watchdogs and fault logging, the fleet dashboard backend, release channels and signing. Use real incident-style detail (a number, a ticket id, a cause).

- [ ] **Step 1: Write the world** (80 to 110 records, 12 to 25 files) to `tests/eval/bench2/worlds/embedded.json`.
- [ ] **Step 2: Validate the world**

Run: `python -m pytest tests/eval/test_fresh_data.py -q -p no:cacheprovider -k "embedded and (shape or builds or duplicates)"`
Expected: pass. Fix the data until it does.

- [ ] **Step 3: Write 62 to 72 tasks** to `tests/eval/bench2/tasks/test-embedded.json`, labelled as the guide says (about a third empty; include empty tasks whose words collide with records of another area).
- [ ] **Step 4: Validate**

Run: `python -m pytest tests/eval/test_fresh_data.py -q -p no:cacheprovider -k embedded`
Expected: pass.

- [ ] **Step 5: Commit**

```bash
git add tests/eval/bench2/worlds/embedded.json tests/eval/bench2/tasks/test-embedded.json
git commit -m "data: fresh split, embedded world and its tasks"
```

**Reviewer checklist (this task's review is a label review; the reviewer must also not read retrieval code):** read the world, then (a) every empty task: confirm no stored record is something a competent engineer would want shown, and that at least five of them share words with records of another area; (b) at least 20 non-empty tasks chosen across the file: confirm each `relevant` key is needed and that no clearly needed record is missing from `relevant` and `acceptable`; (c) no label names a superseded, retracted or pinned record; (d) tasks read like requests to a coding agent and are not trivially copied from record text. Report mislabels by task text and key; the implementer corrects them before the review closes.

---

### Task 3: the `gameserver` world and its tasks (blind authoring)

Same files, rules, steps, blind rule and reviewer checklist as Task 2, with `embedded` replaced by `gameserver` in every path and command, and the commit message `data: fresh split, gameserver world and its tasks`.

**World brief:** the backend of a multiplayer game: matchmaking and lobbies, the simulation tick loop and netcode, anti-cheat, leaderboards and ranked seasons, save games and cloud sync, live-ops events and economy tuning, region failover, player reports and moderation, build and patch rollout. Use real incident-style detail.

---

### Task 4: the `compiler` world and its tasks (blind authoring)

Same files, rules, steps, blind rule and reviewer checklist as Task 2, with `embedded` replaced by `compiler` in every path and command, and the commit message `data: fresh split, compiler world and its tasks`.

**World brief:** the toolchain of a small statically typed language: lexer and parser, type inference, intermediate representation and optimisation passes, code generation, the package manager and lockfile, the language server, incremental builds and caching, diagnostics and error messages, the standard library, release process. Use real incident-style detail.

---

### Task 5: lock the split and run the baseline once

**Files:**
- Create: `tests/eval/bench2/test.sha256`, `tests/eval/bench2/bench2.sha256`, `tests/eval/test_fresh_lock.py`, `tests/eval/bench2/RESULTS.md`, `tests/eval/bench2/runs/test-baseline.json`

**Interfaces:**
- Consumes Tasks 1-4. Produces the locked split and the recorded baseline that Tasks 10-12 compare against.

- [ ] **Step 1: Write `tests/eval/test_fresh_lock.py`**

```python
"""The fresh split is locked: an edit shows up here and must be argued for in review."""
import hashlib

from tests.eval.bench import model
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


def test_the_runner_is_not_part_of_the_lock_but_the_old_benchmark_still_is():
    # tests/eval/test_bench_data.py::test_benchmark_definition_files_are_unchanged guards the old
    # files; this checks that the lock list here did not grow to include or drop the runner by accident.
    assert "run.py" not in DEFINITION
    assert (model.BENCH / "bench.sha256").exists()
```

- [ ] **Step 2: Run it to verify it fails** (no lock files yet)

Run: `python -m pytest tests/eval/test_fresh_lock.py -q -p no:cacheprovider`
Expected: 2 failed (`test.sha256 is missing`, `bench2.sha256 is missing`), 1 passed.

- [ ] **Step 3: Create the lock files from the committed data.** Hash each file after normalising CRLF to LF, one line per file in the form `<sha256>  <name>`:

```bash
python - <<'EOF'
import hashlib, pathlib
root = pathlib.Path("tests/eval/bench2")
def d(p): return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
tasks = sorted((root / "tasks").glob("test-*.json"))
(root / "test.sha256").write_text("".join(f"{d(p)}  {p.name}\n" for p in tasks), newline="\n")
names = ["worlds/embedded.json", "worlds/gameserver.json", "worlds/compiler.json", "data.py"]
(root / "bench2.sha256").write_text("".join(f"{d(root / n)}  {n}\n" for n in names), newline="\n")
EOF
```

- [ ] **Step 4: Run the lock tests, then the whole fresh-data and old-lock checks**

Run: `python -m pytest tests/eval/test_fresh_lock.py tests/eval/test_fresh_data.py tests/eval/test_fresh_run.py tests/eval/test_bench_data.py -q -p no:cacheprovider`
Expected: all pass (the generic-words test now runs because all three worlds exist; if it fails, the worlds do not share enough ordinary vocabulary: report to the controller, do not edit the data after the lock without a ruling).

- [ ] **Step 5: Commit the lock on its own**

```bash
git add tests/eval/bench2/test.sha256 tests/eval/bench2/bench2.sha256 tests/eval/test_fresh_lock.py
git commit -m "test: lock the fresh recall split by checksum"
```

- [ ] **Step 6: Run the baseline exactly once** on the unchanged retriever. Do not change anything under `src/` in response to the figures.

Run: `PYTHONPATH=src python -m tests.eval.bench2.run --label baseline --save`
Expected: a table (tasks about 200, a third empty) and `saved tests/eval/bench2/runs/test-baseline.json`.

- [ ] **Step 7: Write `tests/eval/bench2/RESULTS.md`** with a "Baseline (unchanged retriever, run once)" section: the table of Step 6 verbatim, the date and the commit hash of the lock commit, the per-world task and empty counts, and the sentence "No retriever code was changed in response to these figures." Add a section "Label review" listing, per world, how many labels the reviewers corrected before the lock (from the Task 2-4 reports).

- [ ] **Step 8: Verify and commit**

Run: `python -m pytest tests -q -p no:cacheprovider` (expect all green) and `PYTHONPATH=src python -m tests.eval.run --service` (scorecard unchanged: recall 1.00, leaks 0, abstention 1.00).

```bash
git add tests/eval/bench2/RESULTS.md tests/eval/bench2/runs/test-baseline.json
git commit -m "docs: baseline of the unchanged retriever on the fresh split"
```

**STOP after this task.** The controller finishes Phase A (push, PR, merge by the user), then creates `feature/recall-confirmer` from the updated `main`.

---

## PHASE B: the confirmer

### Task 6: `confirm.py`, the pure part (`Confirmer`, `Policy`, `decide`, `CachedConfirmer`)

**Files:**
- Create: `src/agent_memory/retrieval/confirm.py`, `tests/test_confirm_decide.py`

**Interfaces:**
- Produces in `agent_memory.retrieval.confirm`:
  - `class Confirmer` with `scores(self, task: str, texts: Sequence[str]) -> List[float]` (base raises `NotImplementedError`).
  - `@dataclass(frozen=True) class Policy: tau: float; tau_top: Optional[float] = None; exempt_strong: bool = False`.
  - `decide(policy, scores: Dict[NodeRef, float], strong: Set[NodeRef]) -> Set[NodeRef]`, the refs to keep among the scored ones.
  - `class CachedConfirmer(Confirmer)` wrapping another confirmer; `.cache`, `.calls`.
- `NodeRef` comes from `agent_memory.record`.

- [ ] **Step 1: Write the failing tests `tests/test_confirm_decide.py`**

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_confirm_decide.py -q -p no:cacheprovider`
Expected: `ModuleNotFoundError: No module named 'agent_memory.retrieval.confirm'`.

- [ ] **Step 3: Write `src/agent_memory/retrieval/confirm.py`** (the model-backed class is added in Task 8; this file imports no model library)

```python
"""Optional relevance confirmation of ranked candidates.

A `Confirmer` scores how relevant each record text is to a task (higher is more relevant, on the
model's own scale). A `Policy` says what to do with the scores: drop a candidate below `tau`, and
return none of the scored candidates when the best of them is below `tau_top`. `decide` is the pure
rule; `Retriever.recall` applies it. Nothing here imports a model library.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ..record import NodeRef


class Confirmer:
    """Scores texts against a task. Higher means more relevant; the scale is the model's own."""

    def scores(self, task: str, texts: Sequence[str]) -> List[float]:
        raise NotImplementedError


@dataclass(frozen=True)
class Policy:
    tau: float                              # a scored candidate below this is dropped
    tau_top: Optional[float] = None         # no scored candidate at or above this: drop them all
    exempt_strong: bool = False             # strong lexical evidence is exempt from the tau drop,
    #                                         not from the tau_top gate


def decide(policy: Policy, scores: Dict[NodeRef, float], strong: Set[NodeRef]) -> Set[NodeRef]:
    """The refs to keep among the scored ones. Pinned records are never scored, so never here."""
    if not scores:
        return set()
    if policy.tau_top is not None and max(scores.values()) < policy.tau_top:
        return set()
    return {ref for ref, score in scores.items()
            if score >= policy.tau or (policy.exempt_strong and ref in strong)}


class CachedConfirmer(Confirmer):
    """Remembers each (task, text) score of `inner`, so a grid of policies costs one model pass."""

    def __init__(self, inner: Confirmer):
        self.inner = inner
        self.cache: Dict[Tuple[str, str], float] = {}
        self.calls = 0                      # texts actually sent to the inner confirmer

    def scores(self, task: str, texts: Sequence[str]) -> List[float]:
        missing = [t for t in dict.fromkeys(texts) if (task, t) not in self.cache]
        if missing:
            self.calls += len(missing)
            for text, score in zip(missing, self.inner.scores(task, missing)):
                self.cache[(task, text)] = float(score)
        return [self.cache[(task, t)] for t in texts]
```

- [ ] **Step 4: Run to verify the tests pass**

Run: `python -m pytest tests/test_confirm_decide.py -q -p no:cacheprovider`
Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add src/agent_memory/retrieval/confirm.py tests/test_confirm_decide.py
git commit -m "feat: confirm module with the pure decision rule and a score cache"
```

---

### Task 7: the seam in `Retriever.recall` and `AgentMemory.attach_confirmer`

**Files:**
- Modify: `src/agent_memory/retrieval/retriever.py` (the `_Ranking` class, `Retriever.__init__`, `_rank`'s return, `recall`; add `Retriever._confirmed`), `src/agent_memory/memory.py` (add `attach_confirmer` beside `attach_semantic`)
- Create: `tests/test_confirm_recall.py`

**Interfaces:**
- Consumes Task 6's `Confirmer`, `Policy`, `decide`.
- Produces `Retriever.confirmer` and `Retriever.confirm_policy` (both `None` by default), `AgentMemory.attach_confirmer(confirmer, policy)` (pass `None, None` to detach), and `_Ranking.strong(ref) -> bool`.
- Contract of the seam: applied in `Retriever.recall` to the result of `_rank`, before `ranked_refs`, the pinned additions and the token budget. `check()` and the guardrail path are not touched. Scored candidates are the ranked refs that are not pinned (`rec.priority == "must" and rec.scope == ["*"]`). The query is `query` of `recall` (task plus symbols). With an empty `query.strip()` nothing is scored and nothing filtered. Failure (an exception, or a score list of the wrong length) returns the ranking unfiltered and logs one warning per retriever.

- [ ] **Step 1: Write the failing tests `tests/test_confirm_recall.py`**

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_confirm_recall.py -q -p no:cacheprovider`
Expected: failures with `AttributeError: 'AgentMemory' object has no attribute 'attach_confirmer'`.

- [ ] **Step 3: Implement.** In `src/agent_memory/retrieval/retriever.py`:

(a) Import: `from .confirm import Confirmer, Policy, decide`.

(b) `_Ranking` gains an optional third argument (default: nothing is strong):

```python
class _Ranking:
    def __init__(self, refs: List[NodeRef], build: Callable[[NodeRef], ScoredMemory],
                 strong: Optional[Callable[[NodeRef], bool]] = None):
        self.refs = refs
        self.item = build
        self.strong = strong or (lambda ref: False)
```

(c) `Retriever.__init__` takes `confirmer: Optional[Confirmer] = None, policy: Optional[Policy] = None` after `semantic`, sets `self.confirmer, self.confirm_policy = confirmer, policy` and `self._confirm_warned = False`. Keep the existing parameters' order for callers; add the new ones last, after `sink`.

(d) At the end of `_rank`, define the lookup beside `passes` and pass it on:

```python
        def strong(ref: NodeRef) -> bool:
            return scope.get(ref, 0.0) >= SCOPE_FLOOR or _concepts(hits.get(ref, _NONE), words) >= 2

        return _Ranking([order[i] for i in kept], build, strong)
```

(e) Add the method and call it in `recall`:

```python
    def _confirmed(self, ranking: "_Ranking", query: str,
                   cands: Dict[NodeRef, MemoryRecord]) -> "_Ranking":
        """Drops the ranked candidates the confirmer does not confirm. With no confirmer, with no
        task text, or when the confirmer fails, the ranking comes back as it is."""
        policy = self.confirm_policy
        if self.confirmer is None or policy is None or not ranking.refs or not query.strip():
            return ranking
        scored = [ref for ref in ranking.refs
                  if not (cands[ref].priority == "must" and cands[ref].scope == ["*"])]
        if not scored:
            return ranking
        try:
            values = [float(v) for v in self.confirmer.scores(query, [cands[ref].text for ref in scored])]
            if len(values) != len(scored):
                raise ValueError(f"{len(values)} scores for {len(scored)} candidates")
        except Exception as exc:     # the confirmer is optional; never fail a recall on it
            if not self._confirm_warned:
                log.warning("confirmer failed and was skipped: %s", exc)
                self._confirm_warned = True
            return ranking
        scores = dict(zip(scored, values))
        strong = {ref for ref in scored if ranking.strong(ref)} if policy.exempt_strong else set()
        keep = decide(policy, scores, strong)
        return _Ranking([ref for ref in ranking.refs if ref not in scores or ref in keep],
                        ranking.item, ranking.strong)
```

and in `recall`, directly after `ranking = self._rank(query, files, kinds, cands=cands)`:

```python
        ranking = self._confirmed(ranking, query, cands)
```

In `src/agent_memory/memory.py`, beside `attach_semantic`:

```python
    def attach_confirmer(self, confirmer, policy) -> None:
        """Add an optional relevance confirmer (see retrieval/confirm.py): after ranking, recall drops
        the candidates `policy` does not keep, judged by `confirmer.scores(task, texts)`. Pass
        `None, None` to remove it. Nothing is attached by default."""
        self._retriever.confirmer = confirmer
        self._retriever.confirm_policy = policy
```

- [ ] **Step 4: Run the new tests, then the retriever, recall and bench suites**

Run: `python -m pytest tests/test_confirm_recall.py tests/test_confirm_decide.py tests/test_retriever.py tests/eval -q -p no:cacheprovider`
Expected: all pass. If the strong-evidence test's fixture does not give the storm record strong evidence, change only the query text until its first assertion holds; do not weaken it.

- [ ] **Step 5: Verify the default path is unchanged**

Run: `python -m pytest tests -q -p no:cacheprovider` and `PYTHONPATH=src python -m tests.eval.run --service`
Expected: the full suite green; scorecard unchanged (recall 1.00, leaks 0, abstention 1.00); `tests/eval/test_bench_dev.py` passes (the dev guard).

- [ ] **Step 6: Commit**

```bash
git add src/agent_memory/retrieval/retriever.py src/agent_memory/memory.py tests/test_confirm_recall.py
git commit -m "feat: an optional confirmer filters ranked candidates in recall (off by default)"
```

---

### Task 8: the cross-encoder confirmer and the `confirm` extra

**Files:**
- Modify: `src/agent_memory/retrieval/confirm.py` (add `MODEL_NAME`, `CrossEncoderConfirmer`), `pyproject.toml` (extra)
- Create: `tests/test_confirm_model.py`

**Interfaces:**
- Consumes `Confirmer` (Task 6). Produces `MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"` and `CrossEncoderConfirmer(model_name=MODEL_NAME, device="cpu", batch_size=32)` with `scores(task, texts)` returning **raw logits** (not sigmoid probabilities), a lazy `_load()`, and `load_seconds`. The grid of Task 9 is defined in logit space.

- [ ] **Step 1: Write the failing tests `tests/test_confirm_model.py`**

```python
import subprocess
import sys

import pytest

from agent_memory.retrieval.confirm import MODEL_NAME, CrossEncoderConfirmer


def test_importing_the_confirm_module_imports_no_model_library():
    code = (
        "import sys, agent_memory\n"
        "before = set(sys.modules)\n"
        "import agent_memory.retrieval.confirm\n"
        "new = set(sys.modules) - before\n"
        "bad = sorted(m for m in new if m.split('.')[0] in ('sentence_transformers', 'torch', 'transformers'))\n"
        "print(bad)\n"
        "raise SystemExit(1 if bad else 0)\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                          cwd=".", env={**__import__("os").environ})
    assert done.returncode == 0, done.stdout + done.stderr


def test_constructing_the_confirmer_loads_nothing():
    confirmer = CrossEncoderConfirmer()
    assert confirmer._model is None and confirmer.model_name == MODEL_NAME


@pytest.fixture(scope="module")
def loaded():
    pytest.importorskip("sentence_transformers")
    import os
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    confirmer = CrossEncoderConfirmer()
    try:
        confirmer.scores("warm up", ["x"])
    except Exception as exc:      # the model is not in the local cache
        pytest.skip(f"model not available offline: {exc}")
    return confirmer


def test_a_relevant_text_scores_above_an_unrelated_one(loaded):
    task = "cap the retries of the webhook sender"
    relevant, unrelated = ("webhook delivery retries are capped at five attempts",
                           "the cafeteria menu changes on Mondays")
    a, b = loaded.scores(task, [relevant, unrelated])
    assert a > b


def test_scores_are_raw_logits_not_probabilities(loaded):
    scores = loaded.scores("cap the retries of the webhook sender",
                           ["the cafeteria menu changes on Mondays", "webhook retries capped at five"])
    assert min(scores) < 0 or max(scores) > 1, scores     # a sigmoid would keep both inside (0, 1)


def test_an_empty_list_scores_to_an_empty_list(loaded):
    assert loaded.scores("task", []) == []
```

(The first test needs `agent_memory` importable in a clean interpreter; run the suite with the repository's usual `PYTHONPATH=src` or the editable install. If `-I` hides the path, drop `-I` and pass `PYTHONPATH` in `env`.)

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/test_confirm_model.py -q -p no:cacheprovider`
Expected: import error for `MODEL_NAME`.

- [ ] **Step 3: Implement.** Append to `src/agent_memory/retrieval/confirm.py` (add `import time` at the top):

```python
MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class CrossEncoderConfirmer(Confirmer):
    """A sentence-transformers cross-encoder as a confirmer (the optional extra `confirm`).

    `scores` returns the model's raw logits. The model loads on the first call, so constructing the
    confirmer, and importing this module, import no model library. Offline use is the caller's
    choice (set HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE before the first call)."""

    def __init__(self, model_name: str = MODEL_NAME, device: str = "cpu", batch_size: int = 32):
        self.model_name, self.device, self.batch_size = model_name, device, batch_size
        self._model = None
        self.load_seconds = 0.0

    def _load(self) -> None:
        started = time.perf_counter()
        from sentence_transformers import CrossEncoder       # optional extra: confirm
        self._model = CrossEncoder(self.model_name, device=self.device)
        self.load_seconds = time.perf_counter() - started

    def scores(self, task: str, texts: Sequence[str]) -> List[float]:
        if not texts:
            return []
        if self._model is None:
            self._load()
        pairs = [(task, text) for text in texts]
        return [float(v) for v in self._predict(pairs)]

    def _predict(self, pairs):
        raise NotImplementedError("replaced in Step 4")
```

- [ ] **Step 4: Make `_predict` return raw logits for the installed version (5.1.2).** `CrossEncoder.predict` applies the model's default activation, which may be a sigmoid. Inspect `inspect.signature(CrossEncoder.predict)` and the loaded model's `activation_fn` / `default_activation_function`, and implement `_predict` so that it returns the pre-activation logits for a single-label model (for example by passing an identity activation under whatever keyword the installed version uses, or by calling the model's forward pass). Replace the `NotImplementedError` body. The test `test_scores_are_raw_logits_not_probabilities` is the check. Record in your report the keyword you used and the observed score range of a relevant and an unrelated pair.

- [ ] **Step 5: Add the extra** to `pyproject.toml` under `[project.optional-dependencies]`, after `graph-embeddings`:

```toml
confirm = [
    "sentence-transformers>=4.0.2",
]
```

Do not add it to `all`.

- [ ] **Step 6: Run the tests**

Run: `python -m pytest tests/test_confirm_model.py tests/test_confirm_decide.py tests/test_confirm_recall.py -q -p no:cacheprovider`
Expected: pass (the model-backed tests skip if the model or library is missing).

- [ ] **Step 7: Commit**

```bash
git add src/agent_memory/retrieval/confirm.py pyproject.toml tests/test_confirm_model.py
git commit -m "feat: a lazy sentence-transformers cross-encoder confirmer and the confirm extra"
```

---

### Task 9: the dev trial harness and the pre-registered selection rule

**Files:**
- Create: `tests/eval/bench2/trials.py`, `tests/eval/test_fresh_trials.py`

**Interfaces:**
- Consumes `tests.eval.bench` (`model.load_tasks("dev")`, `model.load_world`, `model.WORLDS`, `build.build_world`, `judge`), `agent_memory.retrieval.confirm` (`CachedConfirmer`, `CrossEncoderConfirmer`, `Policy`).
- Produces, in `tests.eval.bench2.trials`: the **fixed grid** `TAUS = (-100.0, -8.0, -6.0, -4.0, -2.0, 0.0, 2.0, 4.0)`, `TAU_TOPS = (None, -4.0, -2.0, 0.0, 2.0, 4.0)`, `EXEMPT = (False, True)` (96 settings; `tau=-100.0` is "gate only"); `MODELS = {"minilm": "cross-encoder/ms-marco-MiniLM-L-6-v2", "bge-base": "BAAI/bge-reranker-base"}`; `dev_worlds()` (context manager yielding `(tasks, built)` for the old dev split); `run_dev(tasks, built, confirmer, policy) -> dict` with keys `hits, total, noise_tokens (per task), noise_records, clean, empty, leaks, missed ([[world, task, key], ...])`; `sweep(confirmer) -> list of dicts` (a `policy` entry plus the `run_dev` keys, plus `baseline` figures separately); `select(rows, baseline) -> Optional[dict]`; `latency(confirmer, policy, tasks, built) -> dict(median_ms, p95_ms, baseline_median_ms, baseline_p95_ms, load_seconds)`; and `main(argv)` with `--model minilm|bge-base`, `--save`.

**The selection rule (copy exactly; spec section 5):** among rows with `leaks == 0` and `missed` containing no record that the unchanged retriever (the baseline run in the same process) did not also miss, choose the row with the smallest `noise_tokens` (the largest cut); ties go to the higher `tau`, then the higher `tau_top` (`None` counts lowest), then `exempt_strong=False`. If no row qualifies, return `None`.

- [ ] **Step 1: Write the failing tests `tests/eval/test_fresh_trials.py`**

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/eval/test_fresh_trials.py -q -p no:cacheprovider`
Expected: `ModuleNotFoundError` for `tests.eval.bench2.trials`.

- [ ] **Step 3: Write `tests/eval/bench2/trials.py`.** Required contents:
  - The constants and `settings()` (yields `Policy` for every combination, `tau`-major order) exactly as in the interface block.
  - `select(rows, baseline)` implementing the rule above; eligible means `row["leaks"] == 0` and `{tuple(m) for m in row["missed"]} <= {tuple(m) for m in baseline["missed"]}`; sort key `(row["noise_tokens"], -tau, -(tau_top if not None else -inf), exempt_strong)` ascending, return the first or `None`.
  - `dev_worlds()` and `run_dev()` modelled on `tests/eval/bench/arms.py`'s `dev_worlds` and `run` (read them for shape only; do not import `arms`): build each old world that has dev tasks into a temporary directory, call `built.memory.attach_confirmer(confirmer, policy)` (or `(None, None)` for the baseline), recall with `built.service.recall(t.task, t.files, max_tokens=2000)["prompt"]`, judge with `judge.judge`, summarise with `judge.summarise`; return the keys listed in the interface block.
  - `sweep(confirmer)`: one baseline `run_dev(None, None)`, then one `run_dev(CachedConfirmer(confirmer), policy)` per setting reusing a single `CachedConfirmer` across all settings.
  - `latency(...)`: time each dev recall (median and p95 in ms) with the confirmer on (policy from the argument, scores already cached is wrong for timing: use an uncached `CrossEncoderConfirmer`) and off; report the model's `load_seconds`.
  - `main`: sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, builds `CrossEncoderConfirmer(MODELS[name])`, prints one table row per setting (policy fields, hits/total, noise tokens per task, clean/empty, leaks, records lost against baseline), the baseline row, the selection (minilm only), and with `--save` writes `tests/eval/bench2/runs/dev-confirm-<model>.json` (refuse to overwrite without `--force`).

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/eval/test_fresh_trials.py -q -p no:cacheprovider`
Expected: 7 passed. The model-backed `main` is not run by the suite.

- [ ] **Step 5: Smoke-test the harness on one setting** (bounded, offline): `PYTHONPATH=src python -c "from tests.eval.bench2 import trials; print(len(list(trials.settings())))"` prints 96. Do not run the sweep here; Task 10 does.

- [ ] **Step 6: Commit**

```bash
git add tests/eval/bench2/trials.py tests/eval/test_fresh_trials.py
git commit -m "test: dev trial harness for the confirmer with the pre-registered selection rule"
```

---

### Task 10: run the dev trials and pre-register the chosen setting

**Files:**
- Modify: `tests/eval/bench2/RESULTS.md` (add a "Dev trials" section)
- Create: `tests/eval/bench2/runs/dev-confirm-minilm.json`, `tests/eval/bench2/runs/dev-confirm-bge-base.json`, `tests/eval/bench2/chosen.json`

**Interfaces:**
- Consumes Task 9's harness. Produces `chosen.json`, which Task 11 reads: `{"chosen": true, "model": "cross-encoder/ms-marco-MiniLM-L-6-v2", "tau": ..., "tau_top": ... or null, "exempt_strong": ..., "dev": {...}, "latency": {...}}`, or `{"chosen": false, "reason": "..."}`.

- [ ] **Step 1: Run the sweep for the pinned model**

Run: `PYTHONPATH=src python -m tests.eval.bench2.trials --model minilm --save`
Expected: 96 rows, the baseline row, a selection or "no setting qualifies", and `runs/dev-confirm-minilm.json`.

- [ ] **Step 2: Run the size comparison** (dev only, informational; it never changes the pinned model)

Run: `PYTHONPATH=src python -m tests.eval.bench2.trials --model bge-base --save`

- [ ] **Step 3: Measure latency** for the chosen setting with the pinned model (median and p95 per dev recall, on and off, and the model load time); skip if no setting was chosen.

- [ ] **Step 4: Write `chosen.json`** from the minilm selection (the bge-base result is recorded in RESULTS.md only). If `select` returned `None`, write `{"chosen": false, "reason": "no setting kept every dev record the unchanged retriever kept with zero leaks"}`.

- [ ] **Step 5: Write the "Dev trials" section of `tests/eval/bench2/RESULTS.md`:** the full 96-row table for minilm (policy, hits/total, noise tokens per task, noise cut against the dev baseline, clean-abstain on dev, leaks, records lost), the baseline row, the selected setting and why (the rule), the bge-base comparison table (same columns, no selection), the latency figures, and a plain sentence stating that these are dev numbers, tuned against, and optimistic.

- [ ] **Step 6: Commit before touching the fresh split.** This commit is the pre-registration.

```bash
git add tests/eval/bench2/RESULTS.md tests/eval/bench2/runs/dev-confirm-minilm.json tests/eval/bench2/runs/dev-confirm-bge-base.json tests/eval/bench2/chosen.json
git commit -m "docs: dev trials of the confirmer and the pre-registered setting"
```

**If `chosen` is false:** report it to the controller and skip Task 11's run. Task 12 records the failure.

---

### Task 11: the bar, the `--confirm` option, and the one run on the fresh split

**Files:**
- Create: `tests/eval/bench2/bar.py`, `tests/eval/test_fresh_bar.py`
- Modify: `tests/eval/bench2/run.py` (add `--confirm PATH` and `--against NAME`), `tests/eval/test_fresh_run.py` (tests for them)
- Create (by the run): `tests/eval/bench2/runs/test-confirmed.json`

**Interfaces:**
- Produces `bar.evaluate(before: dict, after: dict) -> List[Tuple[str, bool, str]]` over two saved summaries (as in `runs/test-*.json` `"summary"`), `bar.lost_records(before_run: dict, after_run: dict) -> List[List[str]]` (records missed in `after` and not in `before`, as `[world, task, key]`), and `run.main` accepting `--confirm PATH` (a `chosen.json`) and `--against NAME` (prints `bar.evaluate` against `runs/test-NAME.json`).
- The bar (spec section 6), exactly: gate **leaks** `after.leaks == 0`; gate **recall** `after_recall >= wilson(before.hits, before.total)[0]`; improvement **noise** `1 - after.noise_tokens / before.noise_tokens >= 0.30` (a zero baseline passes); improvement **clean** `after_clean >= 0.30 and wilson(after.clean, after.empty)[0] > wilson(before.clean, before.empty)[1]`; stretch lines (not pass or fail, reported as "stretch"): noise cut `>= 0.50` and clean `>= 0.80`.

- [ ] **Step 1: Write the failing tests `tests/eval/test_fresh_bar.py`**

```python
from tests.eval.bench2 import bar


def summary(**kw):
    base = dict(tasks=200, empty_tasks=65, relevant_total=250, relevant_hits=243, noise_records=900,
                noise_tokens=40000, clean=0, leaks=0)
    base.update(kw)
    return base


def by_name(before, after):
    return {name: ok for name, ok, _ in bar.evaluate(before, after)}


def test_all_rules_pass_on_a_clear_win():
    after = summary(noise_tokens=24000, clean=30)
    assert all(v for k, v in by_name(summary(), after).items() if not k.startswith("stretch"))


def test_a_leak_fails_the_leak_gate():
    assert not by_name(summary(), summary(leaks=1, noise_tokens=1, clean=60))["leaks"]


def test_recall_below_the_baseline_interval_fails():
    # baseline 243/250 has a Wilson lower bound near 0.9424; 235/250 = 0.94 is below it
    assert not by_name(summary(), summary(relevant_hits=235, noise_tokens=1, clean=60))["recall"]
    assert by_name(summary(), summary(relevant_hits=240, noise_tokens=1, clean=60))["recall"]


def test_noise_must_fall_at_least_thirty_percent():
    assert not by_name(summary(), summary(noise_tokens=30000, clean=30))["noise"]      # 25%
    assert by_name(summary(), summary(noise_tokens=28000, clean=30))["noise"]          # 30%


def test_a_zero_noise_baseline_cannot_fail_the_noise_rule_by_division():
    assert by_name(summary(noise_tokens=0), summary(noise_tokens=0, clean=30))["noise"]


def test_clean_needs_point_three_and_a_lower_bound_above_the_baselines_upper_bound():
    assert not by_name(summary(), summary(noise_tokens=1, clean=15))["clean"]          # 0.23 < 0.30
    assert by_name(summary(), summary(noise_tokens=1, clean=25))["clean"]
    # baseline clean 20/65: its upper bound is about 0.43, so 0.31 is not clearly above it
    assert not by_name(summary(clean=20), summary(noise_tokens=1, clean=21))["clean"]


def test_stretch_lines_are_reported_but_not_pass_fail_rules():
    names = [name for name, _, _ in bar.evaluate(summary(), summary(noise_tokens=1, clean=60))]
    assert "stretch noise (50%)" in names and "stretch clean (0.80)" in names


def test_lost_records_are_those_missed_only_after():
    before = {"tasks": [dict(world="w", task="t1", missed=["k1"]), dict(world="w", task="t2", missed=[])]}
    after = {"tasks": [dict(world="w", task="t1", missed=["k1"]), dict(world="w", task="t2", missed=["k2"])]}
    assert bar.lost_records(before, after) == [["w", "t2", "k2"]]
```

- [ ] **Step 2: Run to verify failure**

Run: `python -m pytest tests/eval/test_fresh_bar.py -q -p no:cacheprovider`
Expected: `ModuleNotFoundError` for `tests.eval.bench2.bar`.

- [ ] **Step 3: Write `tests/eval/bench2/bar.py`**

```python
"""The pre-registered bar of the confirmer round (spec section 6), over two saved summaries."""
from typing import Dict, List, Tuple

from tests.eval.bench.stats import wilson


def _recall(s: Dict) -> float:
    return s["relevant_hits"] / s["relevant_total"] if s["relevant_total"] else 1.0


def _clean(s: Dict) -> float:
    return s["clean"] / s["empty_tasks"] if s["empty_tasks"] else 1.0


def _cut(before: Dict, after: Dict) -> float:
    return 1.0 if not before["noise_tokens"] else 1 - after["noise_tokens"] / before["noise_tokens"]


def evaluate(before: Dict, after: Dict) -> List[Tuple[str, bool, str]]:
    lo, _ = wilson(before["relevant_hits"], before["relevant_total"])
    _, base_hi = wilson(before["clean"], before["empty_tasks"])
    after_lo, _ = wilson(after["clean"], after["empty_tasks"])
    cut = _cut(before, after)
    return [
        ("leaks", after["leaks"] == 0, f"{after['leaks']} leaks"),
        ("recall", _recall(after) >= lo - 1e-12,
         f"{_recall(before):.4f} -> {_recall(after):.4f}; baseline 95% lower bound {lo:.4f}"),
        ("noise", cut >= 0.30 - 1e-12,
         f"noise tokens {before['noise_tokens']} -> {after['noise_tokens']} ({cut:.0%} cut, need 30%)"),
        ("clean", _clean(after) >= 0.30 - 1e-12 and after_lo > base_hi,
         f"clean-abstain {_clean(before):.3f} -> {_clean(after):.3f}; lower bound {after_lo:.3f} "
         f"vs baseline upper bound {base_hi:.3f}; need >= 0.30 and lower > upper"),
        ("stretch noise (50%)", cut >= 0.50 - 1e-12, f"{cut:.0%} cut (reported, not pass or fail)"),
        ("stretch clean (0.80)", _clean(after) >= 0.80 - 1e-12,
         f"{_clean(after):.3f} (reported, not pass or fail)"),
    ]


def lost_records(before_run: Dict, after_run: Dict) -> List[List[str]]:
    """Records the confirmed run missed that the baseline run showed, as [world, task, key]."""
    was_missed = {(t["world"], t["task"], k) for t in before_run["tasks"] for k in t["missed"]}
    return [[t["world"], t["task"], k] for t in after_run["tasks"] for k in t["missed"]
            if (t["world"], t["task"], k) not in was_missed]
```

- [ ] **Step 4: Run to verify the tests pass**

Run: `python -m pytest tests/eval/test_fresh_bar.py -q -p no:cacheprovider`
Expected: 8 passed. If the Wilson boundary cases in the recall or clean tests do not behave as the comments say, compute the interval with `wilson` and fix the test's numbers, not the rule.

- [ ] **Step 5: Add `--confirm` and `--against` to `tests/eval/bench2/run.py`**, with tests in `tests/eval/test_fresh_run.py`:
  - `run_split(confirm=None)`: when given a callable, call it with each built world's `memory` before recalling (`confirm(built.memory)`).
  - `main`: `--confirm PATH` reads the `chosen.json`; if `chosen` is false, print the reason to stderr and return 2; otherwise set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, build one `CrossEncoderConfirmer(chosen["model"])` shared by all worlds and `Policy(tau, tau_top, exempt_strong)` from the file, and pass `lambda memory: memory.attach_confirmer(confirmer, policy)`. `--against NAME` loads `runs/test-NAME.json`, prints each `bar.evaluate` line as `PASS`/`FAIL`/`stretch`, and the `bar.lost_records` list. Unknown-option and value checks stay as they are.
  - Tests (with `run_split` and the confirmer stubbed): `--confirm` with `chosen: false` exits 2 and runs nothing; `--confirm` with a chosen file calls `attach_confirmer` once per world with the file's policy; `--against` prints the bar lines.

- [ ] **Step 6: Run the fresh-split tests and the whole fresh test group**

Run: `python -m pytest tests/eval/test_fresh_run.py tests/eval/test_fresh_bar.py tests/eval/test_fresh_lock.py -q -p no:cacheprovider`
Expected: pass. Commit:

```bash
git add tests/eval/bench2/bar.py tests/eval/test_fresh_bar.py tests/eval/bench2/run.py tests/eval/test_fresh_run.py
git commit -m "test: the confirmer bar and a --confirm option for the fresh-split runner"
```

- [ ] **Step 7: The one run** (skip if `chosen.json` says `chosen: false`; report that instead). Do not pass `--force`; if the run is refused because `test-confirmed.json` exists, stop and report.

Run: `PYTHONPATH=src python -m tests.eval.bench2.run --confirm tests/eval/bench2/chosen.json --label confirmed --save --against baseline`
Expected: the table, `saved .../test-confirmed.json`, and the bar lines with PASS or FAIL. Whatever the outcome, it stands.

- [ ] **Step 8: Commit the run**

```bash
git add tests/eval/bench2/runs/test-confirmed.json
git commit -m "docs: the confirmer run on the fresh split (run once)"
```

---

### Task 12: record the result and finish

**Files:**
- Modify: `tests/eval/bench2/RESULTS.md` (a "Confirmed run" section), `docs/superpowers/specs/2026-11-26-recall-confirmer-design.md` (a "Results" section 11), `README.md` (only if the bar passed)

**Interfaces:**
- Consumes Tasks 10-11. Produces the written outcome and the decision the user makes at finishing.

- [ ] **Step 1: Write the "Confirmed run" section of `RESULTS.md`:** the run's table, the baseline and confirmed figures side by side with their intervals, each bar line with PASS, FAIL or stretch and its figures, the records lost against the baseline (named), the dev latency figures and load time, and a sentence that the fresh split was run once with the setting chosen in the pre-registration commit.
- [ ] **Step 2: Add section 11 "Results" to the spec** in the style of `2026-11-21-recall-quality-design.md` section 10 (a table of the spec's rules 1-6 with results and figures, a reading paragraph, and what was not done). State the outcome plainly: bar met, or the rules that failed. Do not move any rule.
- [ ] **Step 3: If and only if the bar passed**, add a short "Optional relevance confirmer" paragraph to `README.md` next to the other optional channels: the `confirm` extra, `AgentMemory.attach_confirmer(CrossEncoderConfirmer(), Policy(tau=..., tau_top=...))`, the chosen setting and its measured effect, and that it is off unless attached. If the bar did not pass, do not touch the README.
- [ ] **Step 4: Verify.**

Run: `python -m pytest tests -q -p no:cacheprovider` and `PYTHONPATH=src python -m tests.eval.run --service`
Expected: suite green; scorecard unchanged (recall 1.00, leaks 0, abstention 1.00); `tests/eval/test_bench_data.py` and `test_fresh_lock.py` pass (nothing locked moved).

- [ ] **Step 5: Commit**

```bash
git add tests/eval/bench2/RESULTS.md docs/superpowers/specs/2026-11-26-recall-confirmer-design.md README.md
git commit -m "docs: results of the confirmer round"
```

- [ ] **Step 6: Finishing (controller, with the user).** Present the usual menu with the result in the first line. If the gates and the improvement bar all held: option 2 for the whole branch (PR B). Otherwise the recommendation is to keep the confirmer on `experiment/recall-confirmer` (the user pushes it) and to open a small docs-only PR carrying `RESULTS.md` and the spec's results section; the user decides whether to merge the code anyway.
