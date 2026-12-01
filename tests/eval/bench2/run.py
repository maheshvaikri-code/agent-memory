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
