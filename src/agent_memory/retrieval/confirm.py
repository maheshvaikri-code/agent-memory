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
