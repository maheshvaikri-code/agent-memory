# Recall quality, round two: a fresh locked split and a cross-encoder confirmer

Status: design, approved in conversation 2026-11-26 (sections: split, filter, protocol, bar, what merges). Follows `2026-11-21-recall-quality-design.md` (sub-project 4), whose results are in `tests/eval/bench/RESULTS.md`; the lexical levers it measured are held back on the branch `experiment/recall-levers`.

## 1. Purpose and success

Recall still returns records a task has no use for. On the locked test split of sub-project 4 (215 tasks, 70 empty), the unchanged retriever returned 1166.1 noise tokens per task and abstained on none of the 70 empty tasks; the lexical levers cut noise by 20% and abstained on 1 of 70, and failed the rules they were measured against. The remaining noise is ordinary topic words, two-word matches and graph-linked records that a lexical retriever cannot tell from real matches.

This round does two things, in order:

1. **A fresh locked test split.** The old test split was run twice and its failures were analysed, so it can no longer judge a change fairly. A new split is written blind, locked by checksum, and run once on the unchanged retriever.
2. **A cross-encoder confirmer.** A small cross-encoder scores each (task, record) pair and drops candidates that do not look relevant, and can answer a task with nothing when no candidate does. It is an optional extra: the default path stays lexical and zero-dependency.

It succeeds when the fresh split exists, locked and baselined (phase A, always merged), and the confirmer is either shown to meet the bar of section 6 on that split or recorded as a measured failure (phase B). A failed bar is reported as failed; the bar is not moved after the split has been run.

## 2. What is already known (so it is not re-litigated)

- The earlier semantic arm (embedding cosine as a confirmation filter, measured on the dev split only) traded relevant records for noise at about the rate it removed noise: tau 0.5 kept recall (158/160) and cut noise 21% against the baseline's 1139.4 tokens per task, clean-abstain 0/37; tau 0.7 cut 57% but lost 5 dev records and reached clean-abstain 5/37. Relevant and irrelevant cosine scores overlapped heavily.
- A cross-encoder reads the task and the record together and returns an absolute relevance score, so a score floor and a top-score abstention gate are meaningful in a way cosine thresholds were not. Whether it separates these cases is the question this round measures; it is not assumed.
- Three cross-encoders are already in the local Hugging Face cache (`cross-encoder/ms-marco-MiniLM-L-6-v2`, `BAAI/bge-reranker-base`, `BAAI/bge-reranker-v2-m3`), and `sentence-transformers` is installed. No download is needed for the measurements.

## 3. Phase A: the fresh split

- **Content.** Three new worlds, in domains none of `saas`, `pipeline` and `mobile` covers, each of the same shape as the old three (80 to 110 records, 12 to 25 files, at least 12 record kinds, at least six superseded or retracted records), so that the shape tests of `tests/eval/test_bench_data.py` apply to them unchanged. 62 to 72 tasks per world, about 200 in total, 28% to 40% of them empty (no record is useful), matching the old mix. The fresh split is a test split only; trials use the old dev split (section 5).
- **Authorship.** Fresh subagents write each world and its tasks. They receive `tests/eval/bench/AUTHORING.md` and `KINDS` in `src/agent_memory/record.py` and nothing else: no retrieval code, no benchmark results, no old tasks. A separate reviewer subagent checks the labels (which records a task needs, which tasks are empty) against the worlds, again without retrieval code.
- **Location and lock.** `tests/eval/bench2/` (worlds, tasks, a checksum file, results). It reuses `build.py`, `judge.py`, `stats.py` and `model.py` from `tests/eval/bench/` unchanged; those files and the old split keep their existing checksums, and a test fails if any of them changes. The new split is committed on its own, a checksum test fails if it changes afterwards, and it is not part of the default `pytest` run (a separate command runs it, as for the old split).
- **Baseline.** The unchanged retriever is run on the fresh split once, and the figures (recall, leaks, noise tokens per task, clean-abstain with 95% intervals, latency) are recorded. Nothing in the retriever is changed in response to them.

## 4. Phase B: the confirmer

- **Seam.** `Retriever.recall`, on the ranked refs returned by `_rank` and before `ranked_refs`, the pinned additions and the token budget are computed. `check()` and the guardrail path are not touched.
- **Interface.** `retrieval/confirm.py` defines a `Confirmer` with one method, `scores(task_text, texts) -> list[float]`, and a `CrossEncoderConfirmer` that implements it with a pinned cross-encoder. `Retriever.__init__` takes `confirmer=None` the way it takes `semantic=None`. The record text scored is the text recall would render.
- **Rules applied to the ranked candidates.**
  1. A candidate whose score is below `tau` is dropped. Pinned records (`must`, scope `*`) and carried session items are exempt, as they already bypass the relevance floor.
  2. When no non-exempt candidate scores at or above `tau_top`, none of them is returned (abstention). Exempt items are still returned.
  3. Optionally, candidates with strong lexical evidence (two or more concepts, or in scope) are exempt from rule 1. Whether this helps is a dev trial (section 5).
- **Failure behaviour.** Like the existing semantic channel, a confirmer that cannot load or raises must never fail a recall: the recall proceeds unfiltered and logs one warning.
- **Optional extra.** The model library is imported only when a confirmer is created; the default path imports nothing new and pays nothing. A new extra `confirm` lists the dependency; its version floor is taken from the installed version when the plan is written. The confirmer is attached in code, through `AgentMemory.attach_confirmer(confirmer)`, which mirrors the existing `attach_semantic`; nothing is attached by default. This round adds no service, server, command-line or environment setting for it (the existing optional channel has none either), so every shipped surface behaves as today. The model loads lazily on first use.
- **Pinned model.** `cross-encoder/ms-marco-MiniLM-L-6-v2`, because it is small and recall latency matters. `BAAI/bge-reranker-base` is measured on dev as a size comparison only; switching the pinned model to a heavier one is the user's decision, not a trial outcome.

## 5. Protocol

- **Dev trials** run on the existing 111-task dev split. The grid (values of `tau`, `tau_top`, the rule 3 option, and the two models) is fixed in the plan before the first trial, and every trial is recorded in a table in the results file, including the ones that do not help.
- **Selection rule**, fixed here before the fresh split is touched: among settings with zero dev leaks and no dev record lost against the unchanged retriever (dev baseline at the time of writing: 158/160 recall, 1139.4 noise tokens per task, clean-abstain 0/37), choose the setting with the largest noise-token cut; ties go to the higher `tau`. If no setting meets the condition, no setting is chosen, the fresh split is not run with the confirmer, and the failure is recorded.
- **The fresh split runs once with the chosen setting.** The figures are compared with the phase A baseline on the same tasks.
- **Latency** is measured with the confirmer on (median and p95 of recall at the repository's usual sizes, plus the model load time) and reported, not gated.

## 6. The bar

Fixed before the fresh split is run with the confirmer. A rule that fails is reported as failed.

Hard gates:

1. **Leaks stay 0.**
2. **Recall holds.** The confirmer's must-include recall is not below the lower bound of the 95% interval of the baseline's recall on the same split. The records it loses against the baseline are also counted and named.
3. **The default path is unchanged.** With the confirmer off, the existing latency guard passes, the existing suite passes, and importing the retriever imports neither `sentence_transformers` nor `torch` (a test).
4. **Nothing existing moves.** The scenario, world, held-out, harness and runner files, the old split and its checksums are unchanged.

Improvement bar:

5. **Noise tokens per task fall by at least 30%** against the baseline, on the same tasks.
6. **Clean-abstain is at least 0.30**, and the lower bound of its 95% interval is above the upper bound of the baseline's.

Stretch figures, reported and not pass or fail: the old targets of a 50% noise cut and a clean-abstain of 0.80.

## 7. What merges

- **PR A (phase A):** the fresh split, its tests, the baseline figures and this spec, merged whatever phase B finds.
- **PR B (phase B):** the confirmer, its extra, its tests and the trial table. It merges only if gates 1 to 4 and the improvement bar 5 and 6 all hold. Otherwise the confirmer stays on an `experiment/` branch, the measured result is recorded in the results file and the spec of record, and the user decides whether to merge anyway.

## 8. Tests

- Phase A: the world files load and validate through the existing build step; a label-review checklist; the checksum test; the old files' checksums; the default run skips the new split.
- Phase B, offline and deterministic: a stub `Confirmer` returning fixed scores drives unit tests of rules 1 to 3 (a candidate below `tau` is dropped, pinned items survive, abstention when nothing reaches `tau_top`, the strong-evidence exemption); a confirmer that raises leaves the recall unchanged and warns once; a recall with `confirmer=None` is byte-identical to today's; the import test of gate 3. The model-backed measurements are in the benchmark runs, not in the default suite.

## 9. Known limits

- The worlds are synthetic and share an authoring guide, so the fresh split is independent of the tuning, not a measurement of real use.
- A checksum makes a change visible; it is not a barrier.
- `tau` and `tau_top` are chosen on dev, so dev numbers are optimistic; the fresh split is the unbiased figure.
- About 200 tasks give wide intervals, in particular for clean-abstain with about 65 empty tasks.
- Turning the confirmer on adds model latency and a model dependency; whether it should ever become a default is out of scope here.

## 10. Out of scope

Making the confirmer a default; changing lexical retrieval or the stored data; the other cached models beyond the dev size comparison; ranking changes (the confirmer only filters); real user stores; any service, server, command-line or environment setting for the confirmer.
