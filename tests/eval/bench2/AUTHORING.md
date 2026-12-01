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
