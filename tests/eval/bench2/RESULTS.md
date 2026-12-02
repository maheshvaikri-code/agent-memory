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

## Dev trials

Dev split only (the old dev split, 111 tasks); the fresh split was not touched. The trials harness (`tests/eval/bench2/trials.py`) and the confirmer code exist only on the `experiment/recall-confirmer` branch, not on `main`. Commands (run on that branch): `PYTHONPATH=src python -m tests.eval.bench2.trials --model minilm --save` and `PYTHONPATH=src python -m tests.eval.bench2.trials --model bge-base --save`. Saved runs: `tests/eval/bench2/runs/dev-confirm-minilm.json`, `tests/eval/bench2/runs/dev-confirm-bge-base.json`. Every table below is generated from those files by a script, not copied by hand.

### Decision

The pre-registered rule found only the no-op eligible. Under it (zero leaks, no dev record lost against the unchanged retriever, then the smallest noise), 2 of 96 MiniLM settings were eligible: tau -100 (gate only) with no tau_top gate, with exempt_strong False or True. Both remove no noise at all (0.0% cut) and so cannot meet the 30% noise-cut bar. Every setting that does remove noise loses must-include records the unchanged retriever kept. The decision recorded in `tests/eval/bench2/chosen.json` is therefore `chosen: false`, and the fresh split is not run with the confirmer.

Selection rule (pre-registered, not altered): among rows with zero leaks and no dev record lost versus the unchanged retriever, take the smallest noise tokens; ties go to the higher tau, then the higher tau_top (none lowest), then exempt_strong False.

Rows with zero leaks: 96 of 96. Rows losing no record: 2 of 96. Rows eligible under the rule (both): **2 of 96**. The two eligible rows, in the rule's order:

- tau -100 (gate only), tau_top none, exempt_strong False: 158/160 hits, 1139.4 noise tokens/task (0.0% cut), clean 0/37, leaks 0, lost 0
- tau -100 (gate only), tau_top none, exempt_strong True: 158/160 hits, 1139.4 noise tokens/task (0.0% cut), clean 0/37, leaks 0, lost 0

Columns in the tables below: hits/total are must-include records found; noise is tokens of non-required records per task; noise cut is against the unchanged retriever on the same dev split; clean/empty is clean abstentions over tasks labelled empty; records lost are must-include records the baseline found that this setting missed.

### MiniLM-L6 (cross-encoder/ms-marco-MiniLM-L-6-v2), trade-off between noise cut and records lost

The Pareto frontier of the 96 rows: for each row that lost no more records than any row cutting less, the largest noise cut at that count of lost records. All rows have zero leaks.

| records lost | best noise cut vs baseline | noise tokens/task | hits/total | clean/empty | example policy (tau, tau_top, exempt_strong) | rows with these figures |
|-------------:|---------------------------:|------------------:|-----------:|------------:|:---------------------------------------------|------------------------:|
| 0 | 0.0% | 1139.4 | 158/160 | 0/37 | -100 (gate only), none, False | 2 |
| 11 | 58.4% | 474.4 | 147/160 | 3/37 | -8, none, True | 1 |
| 12 | 59.3% | 463.4 | 146/160 | 6/37 | -4, none, True | 5 |
| 28 | 68.7% | 357.2 | 130/160 | 31/37 | -4, -4, True | 5 |
| 40 | 72.3% | 315.3 | 118/160 | 36/37 | -4, -2, True | 5 |
| 48 | 88.9% | 126.4 | 110/160 | 16/37 | -8, none, False | 1 |
| 55 | 90.5% | 107.9 | 103/160 | 31/37 | -8, -4, False | 1 |
| 61 | 91.8% | 93.1 | 97/160 | 36/37 | -8, -2, False | 1 |
| 67 | 93.9% | 69.7 | 91/160 | 27/37 | -6, none, False | 1 |
| 71 | 94.3% | 64.5 | 87/160 | 32/37 | -6, -4, False | 1 |
| 76 | 95.0% | 56.5 | 82/160 | 37/37 | -6, -2, False | 1 |
| 77 | 95.7% | 48.6 | 81/160 | 33/37 | -4, none, False | 2 |
| 81 | 96.2% | 43.7 | 77/160 | 37/37 | -4, -2, False | 1 |
| 87 | 96.4% | 41.4 | 71/160 | 37/37 | -4, 0, False | 1 |
| 89 | 96.8% | 36.9 | 69/160 | 37/37 | -2, none, False | 3 |
| 92 | 96.8% | 36.3 | 66/160 | 37/37 | -2, 0, False | 1 |
| 102 | 97.3% | 31.2 | 56/160 | 37/37 | 0, none, False | 4 |
| 111 | 97.3% | 30.7 | 47/160 | 37/37 | 0, 2, False | 1 |
| 114 | 97.4% | 30.1 | 44/160 | 37/37 | 2, none, False | 5 |
| 126 | 97.4% | 29.7 | 32/160 | 37/37 | 0, 4, False | 1 |

Headline: the setting that cuts noise while losing the fewest records loses 11 records for a 58.4% cut; losing 126 records buys a 97.4% cut at most.

### MiniLM-L6 (cross-encoder/ms-marco-MiniLM-L-6-v2), full grid of 96 settings

| tau | tau_top | exempt_strong | hits/total | noise tokens/task | noise cut vs baseline | clean/empty | leaks | records lost |
|----:|--------:|:-------------:|-----------:|------------------:|----------------------:|------------:|------:|-------------:|
| baseline (no confirmer) | - | - | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | - |
| -100 (gate only) | none | False | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | 0 |
| -100 (gate only) | none | True | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | 0 |
| -100 (gate only) | -4 | False | 139/160 | 742.9 | 34.8% | 31/37 | 0 | 19 |
| -100 (gate only) | -4 | True | 139/160 | 742.9 | 34.8% | 31/37 | 0 | 19 |
| -100 (gate only) | -2 | False | 126/160 | 622.4 | 45.4% | 36/37 | 0 | 32 |
| -100 (gate only) | -2 | True | 126/160 | 622.4 | 45.4% | 36/37 | 0 | 32 |
| -100 (gate only) | 0 | False | 111/160 | 580.3 | 49.1% | 36/37 | 0 | 47 |
| -100 (gate only) | 0 | True | 111/160 | 580.3 | 49.1% | 36/37 | 0 | 47 |
| -100 (gate only) | 2 | False | 92/160 | 463.8 | 59.3% | 37/37 | 0 | 66 |
| -100 (gate only) | 2 | True | 92/160 | 463.8 | 59.3% | 37/37 | 0 | 66 |
| -100 (gate only) | 4 | False | 57/160 | 296.9 | 73.9% | 37/37 | 0 | 101 |
| -100 (gate only) | 4 | True | 57/160 | 296.9 | 73.9% | 37/37 | 0 | 101 |
| -8 | none | False | 110/160 | 126.4 | 88.9% | 16/37 | 0 | 48 |
| -8 | none | True | 147/160 | 474.4 | 58.4% | 3/37 | 0 | 11 |
| -8 | -4 | False | 103/160 | 107.9 | 90.5% | 31/37 | 0 | 55 |
| -8 | -4 | True | 130/160 | 362.6 | 68.2% | 31/37 | 0 | 28 |
| -8 | -2 | False | 97/160 | 93.1 | 91.8% | 36/37 | 0 | 61 |
| -8 | -2 | True | 118/160 | 318.9 | 72.0% | 36/37 | 0 | 40 |
| -8 | 0 | False | 89/160 | 86.8 | 92.4% | 36/37 | 0 | 69 |
| -8 | 0 | True | 103/160 | 297.4 | 73.9% | 36/37 | 0 | 55 |
| -8 | 2 | False | 73/160 | 74.2 | 93.5% | 37/37 | 0 | 85 |
| -8 | 2 | True | 86/160 | 238.2 | 79.1% | 37/37 | 0 | 72 |
| -8 | 4 | False | 49/160 | 61.0 | 94.6% | 37/37 | 0 | 109 |
| -8 | 4 | True | 52/160 | 163.7 | 85.6% | 37/37 | 0 | 106 |
| -6 | none | False | 91/160 | 69.7 | 93.9% | 27/37 | 0 | 67 |
| -6 | none | True | 146/160 | 465.9 | 59.1% | 4/37 | 0 | 12 |
| -6 | -4 | False | 87/160 | 64.5 | 94.3% | 32/37 | 0 | 71 |
| -6 | -4 | True | 130/160 | 358.5 | 68.5% | 31/37 | 0 | 28 |
| -6 | -2 | False | 82/160 | 56.5 | 95.0% | 37/37 | 0 | 76 |
| -6 | -2 | True | 118/160 | 315.9 | 72.3% | 36/37 | 0 | 40 |
| -6 | 0 | False | 75/160 | 51.4 | 95.5% | 37/37 | 0 | 83 |
| -6 | 0 | True | 103/160 | 294.3 | 74.2% | 36/37 | 0 | 55 |
| -6 | 2 | False | 60/160 | 45.2 | 96.0% | 37/37 | 0 | 98 |
| -6 | 2 | True | 86/160 | 235.6 | 79.3% | 37/37 | 0 | 72 |
| -6 | 4 | False | 40/160 | 39.2 | 96.6% | 37/37 | 0 | 118 |
| -6 | 4 | True | 52/160 | 161.7 | 85.8% | 37/37 | 0 | 106 |
| -4 | none | False | 81/160 | 48.6 | 95.7% | 33/37 | 0 | 77 |
| -4 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| -4 | -4 | False | 81/160 | 48.6 | 95.7% | 33/37 | 0 | 77 |
| -4 | -4 | True | 130/160 | 357.2 | 68.7% | 31/37 | 0 | 28 |
| -4 | -2 | False | 77/160 | 43.7 | 96.2% | 37/37 | 0 | 81 |
| -4 | -2 | True | 118/160 | 315.3 | 72.3% | 36/37 | 0 | 40 |
| -4 | 0 | False | 71/160 | 41.4 | 96.4% | 37/37 | 0 | 87 |
| -4 | 0 | True | 103/160 | 293.8 | 74.2% | 36/37 | 0 | 55 |
| -4 | 2 | False | 56/160 | 39.1 | 96.6% | 37/37 | 0 | 102 |
| -4 | 2 | True | 86/160 | 235.1 | 79.4% | 37/37 | 0 | 72 |
| -4 | 4 | False | 37/160 | 35.1 | 96.9% | 37/37 | 0 | 121 |
| -4 | 4 | True | 52/160 | 161.1 | 85.9% | 37/37 | 0 | 106 |
| -2 | none | False | 69/160 | 36.9 | 96.8% | 37/37 | 0 | 89 |
| -2 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| -2 | -4 | False | 69/160 | 36.9 | 96.8% | 37/37 | 0 | 89 |
| -2 | -4 | True | 130/160 | 357.2 | 68.7% | 31/37 | 0 | 28 |
| -2 | -2 | False | 69/160 | 36.9 | 96.8% | 37/37 | 0 | 89 |
| -2 | -2 | True | 118/160 | 315.3 | 72.3% | 36/37 | 0 | 40 |
| -2 | 0 | False | 66/160 | 36.3 | 96.8% | 37/37 | 0 | 92 |
| -2 | 0 | True | 103/160 | 293.8 | 74.2% | 36/37 | 0 | 55 |
| -2 | 2 | False | 51/160 | 34.5 | 97.0% | 37/37 | 0 | 107 |
| -2 | 2 | True | 86/160 | 235.1 | 79.4% | 37/37 | 0 | 72 |
| -2 | 4 | False | 34/160 | 32.2 | 97.2% | 37/37 | 0 | 124 |
| -2 | 4 | True | 52/160 | 161.1 | 85.9% | 37/37 | 0 | 106 |
| 0 | none | False | 56/160 | 31.2 | 97.3% | 37/37 | 0 | 102 |
| 0 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 0 | -4 | False | 56/160 | 31.2 | 97.3% | 37/37 | 0 | 102 |
| 0 | -4 | True | 130/160 | 357.2 | 68.7% | 31/37 | 0 | 28 |
| 0 | -2 | False | 56/160 | 31.2 | 97.3% | 37/37 | 0 | 102 |
| 0 | -2 | True | 118/160 | 315.3 | 72.3% | 36/37 | 0 | 40 |
| 0 | 0 | False | 56/160 | 31.2 | 97.3% | 37/37 | 0 | 102 |
| 0 | 0 | True | 103/160 | 293.8 | 74.2% | 36/37 | 0 | 55 |
| 0 | 2 | False | 47/160 | 30.7 | 97.3% | 37/37 | 0 | 111 |
| 0 | 2 | True | 86/160 | 235.1 | 79.4% | 37/37 | 0 | 72 |
| 0 | 4 | False | 32/160 | 29.7 | 97.4% | 37/37 | 0 | 126 |
| 0 | 4 | True | 52/160 | 161.1 | 85.9% | 37/37 | 0 | 106 |
| 2 | none | False | 44/160 | 30.1 | 97.4% | 37/37 | 0 | 114 |
| 2 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 2 | -4 | False | 44/160 | 30.1 | 97.4% | 37/37 | 0 | 114 |
| 2 | -4 | True | 130/160 | 357.2 | 68.7% | 31/37 | 0 | 28 |
| 2 | -2 | False | 44/160 | 30.1 | 97.4% | 37/37 | 0 | 114 |
| 2 | -2 | True | 118/160 | 315.3 | 72.3% | 36/37 | 0 | 40 |
| 2 | 0 | False | 44/160 | 30.1 | 97.4% | 37/37 | 0 | 114 |
| 2 | 0 | True | 103/160 | 293.8 | 74.2% | 36/37 | 0 | 55 |
| 2 | 2 | False | 44/160 | 30.1 | 97.4% | 37/37 | 0 | 114 |
| 2 | 2 | True | 86/160 | 235.1 | 79.4% | 37/37 | 0 | 72 |
| 2 | 4 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 2 | 4 | True | 52/160 | 161.1 | 85.9% | 37/37 | 0 | 106 |
| 4 | none | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 4 | -4 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | -4 | True | 130/160 | 357.2 | 68.7% | 31/37 | 0 | 28 |
| 4 | -2 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | -2 | True | 118/160 | 315.3 | 72.3% | 36/37 | 0 | 40 |
| 4 | 0 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | 0 | True | 103/160 | 293.8 | 74.2% | 36/37 | 0 | 55 |
| 4 | 2 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | 2 | True | 86/160 | 235.1 | 79.4% | 37/37 | 0 | 72 |
| 4 | 4 | False | 30/160 | 29.7 | 97.4% | 37/37 | 0 | 128 |
| 4 | 4 | True | 52/160 | 161.1 | 85.9% | 37/37 | 0 | 106 |

### Latency, cost of scoring on the no-op setting (MiniLM-L6)

Not a chosen setting: the latency pass ran on the only eligible setting, which removes nothing, so these figures are the cost of scoring each dev recall with the model, without any benefit.

| | median ms | p95 ms |
|---|---:|---:|
| unconfirmed recall | 7.9 | 12.8 |
| confirmed (scored) recall | 219.3 | 448.8 |

Model load time: the first (cold) load from the local cache took 22.4 s for MiniLM-L6 (24.0 s for bge-reranker-base), the top-level `load_seconds` of the saved runs; the 0.11 s that the latency pass recorded was a warm re-load. Timings are per dev recall (111 recalls each, one pass, model warm).

### bge-reranker-base (BAAI/bge-reranker-base), informational

Same grid, same dev split, same columns. This is a size comparison only: no selection is made from it and it does not change the pinned model.

Headline: 2 of 96 bge-base rows would be eligible under the rule; they are tau -100 (gate only), tau_top none, exempt_strong False: 158/160 hits, 1139.4 noise tokens/task (0.0% cut), clean 0/37, leaks 0, lost 0; tau -100 (gate only), tau_top none, exempt_strong True: 158/160 hits, 1139.4 noise tokens/task (0.0% cut), clean 0/37, leaks 0, lost 0. The row that cuts noise while losing the fewest records loses 4 records for a 36.0% cut.

Pareto frontier (noise cut against records lost):

| records lost | best noise cut vs baseline | noise tokens/task | hits/total | clean/empty | example policy (tau, tau_top, exempt_strong) | rows with these figures |
|-------------:|---------------------------:|------------------:|-----------:|------------:|:---------------------------------------------|------------------------:|
| 0 | 0.0% | 1139.4 | 158/160 | 0/37 | -100 (gate only), none, False | 2 |
| 4 | 36.0% | 729.2 | 154/160 | 0/37 | -8, none, True | 1 |
| 9 | 55.7% | 505.2 | 149/160 | 6/37 | -6, none, True | 1 |
| 12 | 59.3% | 463.4 | 146/160 | 6/37 | -2, none, True | 4 |
| 23 | 63.1% | 420.6 | 135/160 | 28/37 | -6, -4, True | 1 |
| 25 | 66.1% | 386.2 | 133/160 | 28/37 | -2, -4, True | 4 |
| 50 | 85.7% | 162.6 | 108/160 | 18/37 | -6, none, False | 1 |
| 53 | 87.2% | 145.6 | 105/160 | 29/37 | -6, -4, False | 1 |
| 71 | 89.6% | 118.9 | 87/160 | 36/37 | -6, -2, False | 1 |
| 76 | 95.0% | 57.0 | 82/160 | 31/37 | -4, none, False | 2 |
| 88 | 95.3% | 53.1 | 70/160 | 36/37 | -4, -2, False | 1 |
| 102 | 96.8% | 36.5 | 56/160 | 36/37 | -2, none, False | 3 |
| 116 | 97.1% | 32.9 | 42/160 | 37/37 | -2, 0, False | 1 |
| 122 | 97.3% | 30.7 | 36/160 | 37/37 | 0, none, False | 4 |
| 132 | 97.4% | 30.1 | 26/160 | 37/37 | 0, 2, False | 6 |
| 141 | 97.4% | 30.1 | 17/160 | 37/37 | -4, 4, False | 1 |
| 143 | 97.4% | 29.7 | 15/160 | 37/37 | -2, 4, False | 9 |

Full grid:

| tau | tau_top | exempt_strong | hits/total | noise tokens/task | noise cut vs baseline | clean/empty | leaks | records lost |
|----:|--------:|:-------------:|-----------:|------------------:|----------------------:|------------:|------:|-------------:|
| baseline (no confirmer) | - | - | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | - |
| -100 (gate only) | none | False | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | 0 |
| -100 (gate only) | none | True | 158/160 | 1139.4 | 0.0% | 0/37 | 0 | 0 |
| -100 (gate only) | -4 | False | 141/160 | 789.6 | 30.7% | 28/37 | 0 | 17 |
| -100 (gate only) | -4 | True | 141/160 | 789.6 | 30.7% | 28/37 | 0 | 17 |
| -100 (gate only) | -2 | False | 114/160 | 588.1 | 48.4% | 35/37 | 0 | 44 |
| -100 (gate only) | -2 | True | 114/160 | 588.1 | 48.4% | 35/37 | 0 | 44 |
| -100 (gate only) | 0 | False | 74/160 | 378.9 | 66.7% | 36/37 | 0 | 84 |
| -100 (gate only) | 0 | True | 74/160 | 378.9 | 66.7% | 36/37 | 0 | 84 |
| -100 (gate only) | 2 | False | 50/160 | 235.8 | 79.3% | 37/37 | 0 | 108 |
| -100 (gate only) | 2 | True | 50/160 | 235.8 | 79.3% | 37/37 | 0 | 108 |
| -100 (gate only) | 4 | False | 22/160 | 94.8 | 91.7% | 37/37 | 0 | 136 |
| -100 (gate only) | 4 | True | 22/160 | 94.8 | 91.7% | 37/37 | 0 | 136 |
| -8 | none | False | 134/160 | 518.6 | 54.5% | 1/37 | 0 | 24 |
| -8 | none | True | 154/160 | 729.2 | 36.0% | 0/37 | 0 | 4 |
| -8 | -4 | False | 126/160 | 402.5 | 64.7% | 28/37 | 0 | 32 |
| -8 | -4 | True | 139/160 | 570.4 | 49.9% | 28/37 | 0 | 19 |
| -8 | -2 | False | 104/160 | 320.4 | 71.9% | 35/37 | 0 | 54 |
| -8 | -2 | True | 112/160 | 436.8 | 61.7% | 35/37 | 0 | 46 |
| -8 | 0 | False | 68/160 | 204.7 | 82.0% | 36/37 | 0 | 90 |
| -8 | 0 | True | 73/160 | 266.0 | 76.7% | 36/37 | 0 | 85 |
| -8 | 2 | False | 44/160 | 138.1 | 87.9% | 37/37 | 0 | 114 |
| -8 | 2 | True | 49/160 | 176.1 | 84.5% | 37/37 | 0 | 109 |
| -8 | 4 | False | 21/160 | 63.3 | 94.4% | 37/37 | 0 | 137 |
| -8 | 4 | True | 21/160 | 79.3 | 93.0% | 37/37 | 0 | 137 |
| -6 | none | False | 108/160 | 162.6 | 85.7% | 18/37 | 0 | 50 |
| -6 | none | True | 149/160 | 505.2 | 55.7% | 6/37 | 0 | 9 |
| -6 | -4 | False | 105/160 | 145.6 | 87.2% | 29/37 | 0 | 53 |
| -6 | -4 | True | 135/160 | 420.6 | 63.1% | 28/37 | 0 | 23 |
| -6 | -2 | False | 87/160 | 118.9 | 89.6% | 36/37 | 0 | 71 |
| -6 | -2 | True | 108/160 | 324.7 | 71.5% | 35/37 | 0 | 50 |
| -6 | 0 | False | 58/160 | 79.4 | 93.0% | 37/37 | 0 | 100 |
| -6 | 0 | True | 70/160 | 196.1 | 82.8% | 36/37 | 0 | 88 |
| -6 | 2 | False | 36/160 | 55.0 | 95.2% | 37/37 | 0 | 122 |
| -6 | 2 | True | 47/160 | 128.5 | 88.7% | 37/37 | 0 | 111 |
| -6 | 4 | False | 18/160 | 34.7 | 97.0% | 37/37 | 0 | 140 |
| -6 | 4 | True | 21/160 | 64.2 | 94.4% | 37/37 | 0 | 137 |
| -4 | none | False | 82/160 | 57.0 | 95.0% | 31/37 | 0 | 76 |
| -4 | none | True | 146/160 | 468.3 | 58.9% | 6/37 | 0 | 12 |
| -4 | -4 | False | 82/160 | 57.0 | 95.0% | 31/37 | 0 | 76 |
| -4 | -4 | True | 133/160 | 391.1 | 65.7% | 28/37 | 0 | 25 |
| -4 | -2 | False | 70/160 | 53.1 | 95.3% | 36/37 | 0 | 88 |
| -4 | -2 | True | 106/160 | 302.8 | 73.4% | 35/37 | 0 | 52 |
| -4 | 0 | False | 48/160 | 41.8 | 96.3% | 37/37 | 0 | 110 |
| -4 | 0 | True | 68/160 | 181.7 | 84.1% | 36/37 | 0 | 90 |
| -4 | 2 | False | 31/160 | 35.2 | 96.9% | 37/37 | 0 | 127 |
| -4 | 2 | True | 46/160 | 120.3 | 89.4% | 37/37 | 0 | 112 |
| -4 | 4 | False | 17/160 | 30.1 | 97.4% | 37/37 | 0 | 141 |
| -4 | 4 | True | 20/160 | 63.8 | 94.4% | 37/37 | 0 | 138 |
| -2 | none | False | 56/160 | 36.5 | 96.8% | 36/37 | 0 | 102 |
| -2 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| -2 | -4 | False | 56/160 | 36.5 | 96.8% | 36/37 | 0 | 102 |
| -2 | -4 | True | 133/160 | 386.2 | 66.1% | 28/37 | 0 | 25 |
| -2 | -2 | False | 56/160 | 36.5 | 96.8% | 36/37 | 0 | 102 |
| -2 | -2 | True | 106/160 | 300.2 | 73.6% | 35/37 | 0 | 52 |
| -2 | 0 | False | 42/160 | 32.9 | 97.1% | 37/37 | 0 | 116 |
| -2 | 0 | True | 68/160 | 179.6 | 84.2% | 36/37 | 0 | 90 |
| -2 | 2 | False | 28/160 | 31.2 | 97.3% | 37/37 | 0 | 130 |
| -2 | 2 | True | 46/160 | 119.9 | 89.5% | 37/37 | 0 | 112 |
| -2 | 4 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| -2 | 4 | True | 20/160 | 63.4 | 94.4% | 37/37 | 0 | 138 |
| 0 | none | False | 36/160 | 30.7 | 97.3% | 37/37 | 0 | 122 |
| 0 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 0 | -4 | False | 36/160 | 30.7 | 97.3% | 37/37 | 0 | 122 |
| 0 | -4 | True | 133/160 | 386.2 | 66.1% | 28/37 | 0 | 25 |
| 0 | -2 | False | 36/160 | 30.7 | 97.3% | 37/37 | 0 | 122 |
| 0 | -2 | True | 106/160 | 300.2 | 73.6% | 35/37 | 0 | 52 |
| 0 | 0 | False | 36/160 | 30.7 | 97.3% | 37/37 | 0 | 122 |
| 0 | 0 | True | 68/160 | 179.6 | 84.2% | 36/37 | 0 | 90 |
| 0 | 2 | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 0 | 2 | True | 46/160 | 119.9 | 89.5% | 37/37 | 0 | 112 |
| 0 | 4 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 0 | 4 | True | 20/160 | 63.4 | 94.4% | 37/37 | 0 | 138 |
| 2 | none | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 2 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 2 | -4 | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 2 | -4 | True | 133/160 | 386.2 | 66.1% | 28/37 | 0 | 25 |
| 2 | -2 | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 2 | -2 | True | 106/160 | 300.2 | 73.6% | 35/37 | 0 | 52 |
| 2 | 0 | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 2 | 0 | True | 68/160 | 179.6 | 84.2% | 36/37 | 0 | 90 |
| 2 | 2 | False | 26/160 | 30.1 | 97.4% | 37/37 | 0 | 132 |
| 2 | 2 | True | 46/160 | 119.9 | 89.5% | 37/37 | 0 | 112 |
| 2 | 4 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 2 | 4 | True | 20/160 | 63.4 | 94.4% | 37/37 | 0 | 138 |
| 4 | none | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | none | True | 146/160 | 463.4 | 59.3% | 6/37 | 0 | 12 |
| 4 | -4 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | -4 | True | 133/160 | 386.2 | 66.1% | 28/37 | 0 | 25 |
| 4 | -2 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | -2 | True | 106/160 | 300.2 | 73.6% | 35/37 | 0 | 52 |
| 4 | 0 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | 0 | True | 68/160 | 179.6 | 84.2% | 36/37 | 0 | 90 |
| 4 | 2 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | 2 | True | 46/160 | 119.9 | 89.5% | 37/37 | 0 | 112 |
| 4 | 4 | False | 15/160 | 29.7 | 97.4% | 37/37 | 0 | 143 |
| 4 | 4 | True | 20/160 | 63.4 | 94.4% | 37/37 | 0 | 138 |

These are dev numbers, tuned against, and optimistic; they say nothing certain about how the confirmer behaves on the fresh split.

## Confirmed run

The confirmer was not run on the fresh split. The pre-registered selection (see "Dev trials", "Decision", and `tests/eval/bench2/chosen.json`, `chosen: false`) found no setting that removes noise without losing dev records the unchanged retriever kept: only the two settings that remove nothing (tau -100, no tau_top gate) were eligible, and a setting that removes nothing cannot meet the 30% noise-cut bar. Per section 5 of the spec, when no setting qualifies the fresh split is not run with the confirmer.

The fresh split therefore still has only the unchanged-retriever baseline recorded above (190/199 must-include, clean-abstain 0/73, 1230.9 noise tokens per task, 0 leaks). There is no confirmed fresh-split figure of any kind, and none is implied. The bar of spec section 6 was not evaluated on the fresh split: it was neither passed nor failed there.

| # | Bar rule | Status |
|---|---|---|
| 1 | Leaks stay 0 | not run |
| 2 | Recall holds against the baseline's interval | not run |
| 3 | Default path unchanged | checked without the run: passes (spec section 11) |
| 4 | Nothing existing moves | checked without the run: passes (spec section 11) |
| 5 | Noise tokens per task fall by at least 30% | not run |
| 6 | Clean-abstain at least 0.30 and above the baseline's interval | not run |

The stretch figures (50% noise cut, clean-abstain 0.80) were not run either.

The dev figures that were measured are in "Dev trials" and are tuned against and optimistic. Against the dev baseline (158/160 must-include, 1139.4 noise tokens per task, clean-abstain 0/37): the zero-loss setting cuts 0.0%; the lowest-loss setting that does cut noise loses 11 records for a 58.4% cut with MiniLM-L6 and 4 records for a 36.0% cut with bge-reranker-base. Latency was measured on dev only, on the no-op setting (median 219.3 ms against 7.9 ms unconfirmed, MiniLM-L6).
