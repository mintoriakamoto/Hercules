"""The data an improvement attempt carries.

An :class:`Improvement` is a *proposal*: a problem, the hash of a candidate
solution, and — the part that matters — a :class:`~agent.consensus.proofs.Proof`
that says, in advance and in machine-checkable terms, how the proposal may be
falsified. ``touches`` lists the repo-relative paths the change would edit, so
the safety policy can refuse a proposal that reaches a protected rail *before*
anything is applied.

An :class:`AttemptOutcome` is the record of what a run of the loop did with one
proposal: whether a rail refused it, and otherwise what an independent replay of
its proof produced. Nothing here asserts success; success is derived elsewhere
from a re-run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from agent.consensus.proofs import Observation, Proof

# Outcome strings an attempt can end on.
REFUSED = "refused"  # a safety rail blocked it; proof never ran
VERIFIED = "verified"  # an independent replay met the proof's bar
REFUTED = "refuted"  # an independent replay failed the proof's bar
UNPROVEN = "unproven"  # no independent verdict was produced


@dataclass(frozen=True)
class Improvement:
    """A proposed change, committing up front to how it can be disproven.

    ``proof`` is the whole point: standing comes from re-running it, never from
    ``expected_ratio``-style numbers a proposer asserts about its own work.
    """

    problem: str
    solution_hash: str
    proof: Proof
    touches: tuple[str, ...] = ()
    stake: float = 0.0
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.problem.strip():
            raise ValueError("an improvement must name the problem it addresses")
        if not isinstance(self.proof, Proof):
            raise TypeError("improvement.proof must be a consensus Proof")


@dataclass(frozen=True)
class AttemptOutcome:
    """What one pass of the loop did with one proposal."""

    problem: str
    outcome: str
    verified: bool
    reason: str = ""
    proposer: str = ""
    verifier: Optional[str] = None
    observed: Optional[Observation] = None
    stake_delta: float = 0.0
    ts: int = 0
    touches: tuple[str, ...] = field(default_factory=tuple)

    def to_body(self) -> dict:
        return {
            "problem": self.problem,
            "outcome": self.outcome,
            "verified": self.verified,
            "reason": self.reason,
            "proposer": self.proposer,
            "verifier": self.verifier,
            "observed": self.observed.to_body() if self.observed else None,
            "stake_delta": self.stake_delta,
            "ts": self.ts,
            "touches": list(self.touches),
        }
