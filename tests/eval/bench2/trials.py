"""Dev trials for the recall confirmer, on the OLD dev split only (111 tasks).

    PYTHONPATH=src python -m tests.eval.bench2.trials --model minilm [--save] [--force]

It runs the unchanged retriever once (the baseline, no confirmer), then every setting of the fixed
grid below with a cross-encoder confirmer, and applies the pre-registered selection rule. The grid and
the rule were written down before any run (spec section 5) and are not tuned here. Nothing in this
module touches the fresh split. Importing it loads no model and sets no environment variable;
`main` sets HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE.

Selection rule (pre-registered): among the rows with `leaks == 0` and no missed must-include record
that the unchanged retriever (the baseline run in the same process) did not also miss, choose the
row with the smallest `noise_tokens` (the largest cut); ties go to the higher `tau`, then the higher
`tau_top` (None counts lowest), then `exempt_strong=False`. If no row qualifies, there is no
selection.
"""
import contextlib
import dataclasses
import itertools
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from agent_memory.retrieval.confirm import CachedConfirmer, Confirmer, CrossEncoderConfirmer, Policy
from tests.eval.bench import judge, model
from tests.eval.bench.build import build_world

SPLIT = "dev"
RUNS = Path(__file__).parent / "runs"

TAUS = (-100.0, -8.0, -6.0, -4.0, -2.0, 0.0, 2.0, 4.0)          # -100.0 is "gate only"
TAU_TOPS = (None, -4.0, -2.0, 0.0, 2.0, 4.0)
EXEMPT = (False, True)
MODELS = {"minilm": "cross-encoder/ms-marco-MiniLM-L-6-v2", "bge-base": "BAAI/bge-reranker-base"}


def settings() -> Iterator[Policy]:
    """Every policy of the grid, tau-major."""
    for tau, tau_top, exempt in itertools.product(TAUS, TAU_TOPS, EXEMPT):
        yield Policy(tau=tau, tau_top=tau_top, exempt_strong=exempt)


# -- the selection rule ---------------------------------------------------------------------------

def _triples(rows) -> set:
    return {tuple(m) for m in rows}


def select(rows: List[Dict[str, Any]], baseline: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The pre-registered rule: see the module docstring. Returns the chosen row, or None."""
    kept = _triples(baseline["missed"])
    eligible = [r for r in rows if r["leaks"] == 0 and _triples(r["missed"]) <= kept]
    if not eligible:
        return None

    def key(r):
        p = r["policy"]
        top = p["tau_top"]
        return (r["noise_tokens"], -p["tau"], -(top if top is not None else float("-inf")),
                p["exempt_strong"])

    return min(eligible, key=key)


# -- running the dev split ------------------------------------------------------------------------

@contextlib.contextmanager
def dev_worlds():
    """Yield (tasks, built) for the old dev split: every world that has dev tasks, built in a temp dir."""
    tasks = model.load_tasks(SPLIT)
    with tempfile.TemporaryDirectory() as tmp:
        built = {}
        try:
            for name in model.WORLDS:
                if any(t.world == name for t in tasks):
                    built[name] = build_world(model.load_world(name), Path(tmp) / name)
            yield tasks, built
        finally:
            for item in built.values():
                item.memory.attach_confirmer(None, None)
                getattr(item.memory, "close", lambda: None)()


def _attach(built, confirmer, policy) -> None:
    for item in built.values():
        item.memory.attach_confirmer(confirmer, policy if confirmer is not None else None)


def run_dev(tasks, built, confirmer, policy) -> Dict[str, Any]:
    """One pass over the dev tasks with `confirmer`/`policy` attached (both None: the unchanged retriever).

    `missed` lists [world, task, key] for every must-include record the judge found absent (each
    TaskResult.missed holds the keys of one task). `noise_tokens` is per task."""
    _attach(built, confirmer, policy)
    try:
        results = []
        for t in tasks:
            b = built[t.world]
            prompt = b.service.recall(t.task, t.files, max_tokens=2000)["prompt"]
            results.append(judge.judge(t, prompt, b.key_of, b.world))
    finally:
        _attach(built, None, None)
    s = judge.summarise(results)
    return dict(hits=s.relevant_hits, total=s.relevant_total, noise_tokens=s.noise_tokens_per_task,
                noise_records=s.noise_per_task, clean=s.clean, empty=s.empty_tasks, leaks=s.leaks,
                missed=[[r.world, r.task, k] for r in results for k in r.missed])


def sweep(confirmer, tasks=None, built=None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """The baseline, then every setting of the grid. Returns (rows, baseline): each row is
    {"policy": {tau, tau_top, exempt_strong}, **run_dev keys}; the baseline is the unchanged
    retriever's run_dev dict, run once in this process. One CachedConfirmer serves all settings, so
    the model sees each (task, text) pair once. Pass `tasks` and `built` to reuse worlds."""
    if tasks is None:
        with dev_worlds() as (tasks, built):
            return sweep(confirmer, tasks, built)
    baseline = run_dev(tasks, built, None, None)
    cached = CachedConfirmer(confirmer)
    rows = []
    for policy in settings():
        result = run_dev(tasks, built, cached, policy)
        if not rows and not cached.cache:
            # The retriever fails open when a confirmer raises, so a model that did not load would
            # otherwise give 96 rows that silently equal the baseline. Nothing was scored: stop.
            raise RuntimeError("the confirmer scored nothing in the first confirmed run and probably "
                               "failed to load; the rows would just repeat the unchanged retriever")
        rows.append(dict(policy=dataclasses.asdict(policy), **result))
    return rows, baseline


def _p95(values: List[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]


class _Counting(Confirmer):
    """Passes scores through and counts the batches that really returned scores."""

    def __init__(self, inner: Confirmer):
        self.inner, self.scored = inner, 0

    def scores(self, task, texts):
        out = self.inner.scores(task, texts)
        self.scored += 1
        return out


def latency(confirmer, policy, tasks, built) -> Dict[str, float]:
    """Wall time of each dev recall, confirmed and unconfirmed, in ms. `confirmer` should be an
    uncached CrossEncoderConfirmer (a cache would hide the model's cost). The model is loaded first
    (its load time is `load_seconds`) so the confirmed timings are warm."""
    started = time.perf_counter()
    confirmer.scores("warm up", ["warm up"])
    load_seconds = getattr(confirmer, "load_seconds", None)
    if not load_seconds:
        load_seconds = time.perf_counter() - started

    def timings(c, p) -> List[float]:
        _attach(built, c, p)
        out = []
        try:
            for t in tasks:
                begin = time.perf_counter()
                built[t.world].service.recall(t.task, t.files, max_tokens=2000)
                out.append((time.perf_counter() - begin) * 1000)
        finally:
            _attach(built, None, None)
        return out

    base = timings(None, None)
    counting = _Counting(confirmer)
    conf = timings(counting, policy)
    if tasks and counting.scored == 0:
        raise RuntimeError("the confirmer scored nothing in the confirmed timings and probably failed "
                           "to load; the confirmed latency would only be the unchanged retriever's")
    return dict(median_ms=statistics.median(conf), p95_ms=_p95(conf),
                baseline_median_ms=statistics.median(base), baseline_p95_ms=_p95(base),
                load_seconds=load_seconds)


# -- the command line -----------------------------------------------------------------------------

def _lost(row: Dict[str, Any], baseline: Dict[str, Any]) -> int:
    return len(_triples(row["missed"]) - _triples(baseline["missed"]))


def _fmt_top(v: Optional[float]) -> str:
    return "none" if v is None else f"{v:g}"


HEADER = ("tau     tau_top exempt  hits       noise_tok/task  clean/empty  leaks  lost\n"
          + "-" * 74)


def format_row(row: Dict[str, Any], baseline: Dict[str, Any]) -> str:
    p = row["policy"]
    return (f"{p['tau']:<7g} {_fmt_top(p['tau_top']):<7} {str(p['exempt_strong']):<6}  "
            f"{row['hits']}/{row['total']:<6} {row['noise_tokens']:<15.1f} "
            f"{row['clean']}/{row['empty']:<10} {row['leaks']:<6} {_lost(row, baseline)}")


def format_baseline(baseline: Dict[str, Any]) -> str:
    return (f"{'baseline (no confirmer)':<31}{baseline['hits']}/{baseline['total']:<6} "
            f"{baseline['noise_tokens']:<15.1f} {baseline['clean']}/{baseline['empty']:<10} "
            f"{baseline['leaks']:<6} -")


def _local_model(name: str) -> str:
    """The cached snapshot directory of `name`, so an offline run makes no hub API call; the name
    itself when it is not cached (the load then fails loudly, see main)."""
    try:
        from huggingface_hub import snapshot_download
        return snapshot_download(name, local_files_only=True)
    except Exception:
        return name


class UsageError(Exception):
    """A bad command line; main() prints it on stderr and exits with code 2."""


def _parse(argv: List[str]) -> Tuple[str, bool, bool]:
    known = {"--model", "--save", "--force"}
    name = "minilm"
    for arg in argv:
        if arg.startswith("--") and arg not in known:
            raise UsageError(f"unknown option {arg}")
    if "--model" in argv:
        at = argv.index("--model") + 1
        if at >= len(argv) or argv[at].startswith("--"):
            raise UsageError("missing value after --model")
        name = argv[at]
    if name not in MODELS:
        raise UsageError(f"unknown model {name!r}; choose one of {', '.join(sorted(MODELS))}")
    return name, "--save" in argv, "--force" in argv


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        name, save, force = _parse(argv)
        target = RUNS / f"dev-confirm-{name}.json"
        if save and not force and target.exists():
            raise UsageError(f"refusing to overwrite {target}; pass --force to replace it")
    except UsageError as error:
        sys.stderr.write(f"error: {error}\n")
        return 2

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    confirmer = CrossEncoderConfirmer(_local_model(MODELS[name]))
    confirmer._load()          # a load error surfaces here, before any recall can fail open on it
    out: List[str] = []
    with dev_worlds() as (tasks, built):
        out.append(f"split {SPLIT}: {len(tasks)} tasks, model {name} ({MODELS[name]})")
        rows, baseline = sweep(confirmer, tasks, built)
        chosen = select(rows, baseline) if name == "minilm" else None
        timing = None
        if chosen is not None:
            timing = latency(CrossEncoderConfirmer(_local_model(MODELS[name])), Policy(**chosen["policy"]), tasks, built)
    out += ["", HEADER] + [format_row(r, baseline) for r in rows] + ["", format_baseline(baseline)]
    if name == "minilm":
        if chosen is None:
            out.append("selection: none (no row had zero leaks and lost no record the baseline kept)")
        else:
            out.append("selection: " + json.dumps(chosen["policy"], sort_keys=True)
                       + f"  noise_tok/task {chosen['noise_tokens']:.1f}  hits {chosen['hits']}/{chosen['total']}")
            out.append("latency: " + json.dumps({k: round(v, 2) for k, v in timing.items()}, sort_keys=True))
    else:
        out.append("selection: not applied to this model (the rule selects on minilm only)")
    if save:
        RUNS.mkdir(exist_ok=True)
        saved = dict(split=SPLIT, model=name, model_name=MODELS[name], baseline=baseline, rows=rows,
                     selection=chosen, latency=timing, load_seconds=confirmer.load_seconds)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(saved, indent=1) + "\n")
        out.append(f"saved {target}")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
