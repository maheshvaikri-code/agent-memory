# Fresh recall split: results

## Baseline (unchanged retriever, run once)

Date: 2026-11-29. Lock commit: `b7c349f` (test: lock the fresh recall split by checksum).
Command: `PYTHONPATH=src python -m tests.eval.bench2.run --label baseline --save`
Saved run: `tests/eval/bench2/runs/test-baseline.json`.

```
fresh split, label baseline
tasks 205 (empty 73)
must-include recall   0.9548  (190/199)  95% CI 0.916-0.976
clean-abstain rate    0.0000  (0/73)  95% CI 0.000-0.050
noise per task        20.917 records, 1230.9 tokens
superseded/retracted leaks  0
```

Per world (computed from the saved run):

| world      | tasks | empty | must-include recall | noise records/task | noise tokens/task | leaks |
|------------|------:|------:|---------------------|-------------------:|------------------:|------:|
| embedded   |    69 |    25 | 0.9625 (77/80)      |               20.3 |            1093.9 |     0 |
| gameserver |    71 |    25 | 0.9841 (62/63)      |               22.0 |            1281.3 |     0 |
| compiler   |    65 |    23 | 0.9107 (51/56)      |               20.4 |            1321.3 |     0 |
| total      |   205 |    73 | 0.9548 (190/199)    |               20.9 |            1230.9 |     0 |

Clean-abstain is 0/73 in every world: on every task labelled empty the retriever
still returned records (at least 4, 18.6 on average).

The runner reports the figures as they are; the run was made once and nothing was
re-run. No retriever code was changed in response to these figures.

The spec lists latency among the baseline figures; the unconfirmed retriever's recall
latency is not recorded here and is measured in Phase B on the dev split (trials harness,
baseline_median_ms / baseline_p95_ms), alongside the confirmer's.

## Label review

The three worlds were each reviewed blind by a separate reviewer (no retrieval
code), with the findings fixed before the lock:

- embedded: 2 rounds (fa817b2 -> 97182a2): 6 Important, a Minor list, 2 trap labels.
- gameserver: 1 round: 6 Important, 9 Minor.
- compiler: 1 round: 4 Important, a Minor list.

Two reviewed prose inconsistencies were left in the compiler world on purpose and
were not corrected after review; they carry no label effect:

- `release-notarize-bug` names a publish job while the notarize step runs in the sign job.
- `release-matrix` says a new target needs one matrix entry and one smoke test while
  the workflow has a dedicated smoke job.
