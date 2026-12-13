"""The outer loop: a backlog of targets driven over the fitness ledger.

Items 1 and 2 solve *one* stated problem well. The outer loop Artex runs is a
planner: hold a backlog of things worth improving, pick the next one, drive it
through an attempt, record the result, and move on — until the backlog is spent
or a cycle budget is hit. The :class:`~agent.self_improve.ledger.FitnessLedger`
is the memory that makes this more than a queue: a problem already shown to work
by an *independent* verdict is not proposed again, so re-runs converge instead of
thrashing.

What this module is, and is not:

* It **sequences**. It proposes nothing, reaches no model, edits no tree, and
  signs no verdict. The one thing it does is choose the next
  :class:`~agent.self_improve.proposer.ProposalRequest` and hand it to an
  injected ``attempt`` callable — which carries all the rails (the rail screen,
  the independent gate, the protected-path refusal) from items 1 and 2. A
  backlog entry that *names* a protected path as its goal still gets refused when
  the attempt screens the diff; the planner grants nothing the attempt would not.
* It **never publishes or merges**. Publishing is the attempt's own injected,
  off-by-default step; the planner only records what came back. Nothing here
  reaches outside the process.

The backlog is plain data (a JSON file, re-read before each write), so a crash
loses at most the write in flight and any later session can resume the plan.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.proposer import ProposalRequest
from agent.self_improve.targets import VERIFIED, AttemptOutcome

PENDING = "pending"
DONE = "done"
ABANDONED = "abandoned"

# attempt(request) -> AttemptOutcome. The injected driver (attempt_improvement,
# or a thin wrapper over attempt_with_refinement). It carries every rail.
Attempt = Callable[[ProposalRequest], AttemptOutcome]


def _target_id(problem: str) -> str:
    return hashlib.sha256(problem.encode("utf-8")).hexdigest()[:16]


@dataclass
class Target:
    """One thing the loop means to improve."""

    problem: str
    context: str = ""
    touches_hint: tuple[str, ...] = ()
    priority: int = 0  # higher runs first; ties break on insertion order
    status: str = PENDING
    attempts: int = 0
    last_outcome: str = ""
    order: int = 0  # insertion index, for a stable FIFO tie-break
    id: str = ""

    def __post_init__(self) -> None:
        if not self.problem.strip():
            raise ValueError("a target must name a problem")
        if not self.id:
            self.id = _target_id(self.problem)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "problem": self.problem,
            "context": self.context,
            "touches_hint": list(self.touches_hint),
            "priority": self.priority,
            "status": self.status,
            "attempts": self.attempts,
            "last_outcome": self.last_outcome,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Target":
        return cls(
            problem=d["problem"],
            context=d.get("context", ""),
            touches_hint=tuple(d.get("touches_hint", ())),
            priority=int(d.get("priority", 0)),
            status=d.get("status", PENDING),
            attempts=int(d.get("attempts", 0)),
            last_outcome=d.get("last_outcome", ""),
            order=int(d.get("order", 0)),
            id=d.get("id", ""),
        )

    def request(self) -> ProposalRequest:
        return ProposalRequest(
            problem=self.problem, context=self.context, touches_hint=self.touches_hint
        )


@dataclass
class Planner:
    """A persistent backlog driven over a fitness ledger."""

    backlog_path: os.PathLike | str
    ledger: FitnessLedger
    max_attempts: int = 3
    _targets: List[Target] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        self.backlog_path = Path(self.backlog_path)
        self.backlog_path.parent.mkdir(parents=True, exist_ok=True)
        self._load()

    # --- persistence ---------------------------------------------------------

    def _load(self) -> None:
        if not self.backlog_path.exists():
            self._targets = []
            return
        try:
            raw = json.loads(self.backlog_path.read_text(encoding="utf-8"))
            self._targets = [Target.from_dict(d) for d in raw.get("targets", [])]
        except (ValueError, KeyError, TypeError):
            # A half-written or corrupt backlog: start empty rather than crash.
            self._targets = []

    def _save(self) -> None:
        payload = {"targets": [t.to_dict() for t in self._targets]}
        fd, tmp = tempfile.mkstemp(dir=str(self.backlog_path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.backlog_path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # --- backlog management --------------------------------------------------

    def enqueue(
        self,
        problem: str,
        *,
        context: str = "",
        touches_hint: tuple[str, ...] = (),
        priority: int = 0,
    ) -> Target:
        """Add a target (or return the existing one with the same problem).

        Re-reads the backlog first so a concurrent writer's entries are kept.
        """
        self._load()
        tid = _target_id(problem)
        for t in self._targets:
            if t.id == tid:
                return t
        target = Target(
            problem=problem,
            context=context,
            touches_hint=touches_hint,
            priority=priority,
            order=len(self._targets),
        )
        self._targets.append(target)
        self._save()
        return target

    def targets(self) -> List[Target]:
        return list(self._targets)

    def summary(self) -> dict:
        counts = {PENDING: 0, DONE: 0, ABANDONED: 0}
        for t in self._targets:
            counts[t.status] = counts.get(t.status, 0) + 1
        return {"total": len(self._targets), **counts}

    def _verified_problems(self) -> set[str]:
        """Problems already carried by an independent VERIFIED verdict."""
        return {
            row.get("problem", "")
            for row in self.ledger.history()
            if row.get("outcome") == VERIFIED
        }

    def next_target(self) -> Optional[Target]:
        """The highest-priority pending target not already verified or capped.

        A target whose problem the ledger already records as verified is marked
        done in passing — the independent history is the authority on what works.
        """
        verified = self._verified_problems()
        best: Optional[Target] = None
        for t in self._targets:
            if t.status != PENDING:
                continue
            if t.problem in verified:
                t.status = DONE
                t.last_outcome = VERIFIED
                continue
            if t.attempts >= self.max_attempts:
                t.status = ABANDONED
                continue
            if best is None or (t.priority, -t.order) > (best.priority, -best.order):
                best = t
        self._save()
        return best

    # --- driving the loop ----------------------------------------------------

    def run_next(self, attempt: Attempt) -> Optional[AttemptOutcome]:
        """Drive the next target through one *attempt*; update and persist it.

        Returns the attempt's outcome, or ``None`` when the backlog holds nothing
        runnable. Verified → done; otherwise the target stays pending until it
        hits ``max_attempts``, then is abandoned. The planner records nothing to
        the ledger itself — the attempt does that; this only tracks the backlog.
        """
        target = self.next_target()
        if target is None:
            return None

        outcome = attempt(target.request())
        target.attempts += 1
        target.last_outcome = outcome.outcome
        if outcome.outcome == VERIFIED:
            target.status = DONE
        elif target.attempts >= self.max_attempts:
            target.status = ABANDONED
        self._save()
        return outcome

    def run(self, attempt: Attempt, *, max_cycles: int = 100) -> List[AttemptOutcome]:
        """Drive targets until the backlog is spent or *max_cycles* is reached."""
        results: List[AttemptOutcome] = []
        for _ in range(max_cycles):
            outcome = self.run_next(attempt)
            if outcome is None:
                break
            results.append(outcome)
        return results


__all__ = [
    "PENDING",
    "DONE",
    "ABANDONED",
    "Attempt",
    "Target",
    "Planner",
]
