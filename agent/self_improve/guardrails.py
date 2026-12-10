"""Artex RSI guardrails, as new checks *inside* the loop (item 4).

Artex's RSI.md asks a self-editing loop to hold three extra lines beyond "an
independent proof passed": a bounded edit budget, one-step rollback per change,
and a held-out benchmark set rather than a single crafted proof. The package
already has the others RSI.md names — no self-approval, immutable (protected)
paths, owner approval before merge, verdicts derived from measurement. This
module adds the three that were missing.

Every one of these only ever makes the loop **stricter**. They are new
restrictions, not a re-enabling of any stripped guard, and they touch no
protected path:

* **Edit budget.** A change that touches more files or more lines than the
  budget allows is refused *before* it is applied — a self-improver that wants to
  rewrite half the tree in one step is exactly what the bound is for. A running
  (annealed) total can cap a whole session too.
* **One-step rollback.** The files a change will touch are snapshotted before it
  is applied; if the independent verdict is anything but verified, the snapshot
  is restored, so a refuted or unproven change never lingers in the tree.
* **Held-out benchmarks.** The proposer's own proof is necessary but not
  sufficient: a set of held-out checks, chosen independently of the proposal,
  must *also* pass. A verdict of verified is downgraded to refuted if any
  held-out check fails, so a change cannot be gamed by crafting one narrow proof.

The effects stay injected and the verdict still comes from the independent gate;
this module adds bars, it does not move the oracle.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Dict, Optional, Sequence

from agent.consensus.identity import Identity
from agent.consensus.proofs import Proof, ProofRunner, make_runner
from agent.self_improve.attempt import Execute
from agent.self_improve.gate import ProofGate
from agent.self_improve.harness import Publisher, run_improvement
from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.proposer import Proposal, paths_in_diff
from agent.self_improve.targets import REFUSED, AttemptOutcome

# ---------------------------------------------------------------------------
# Edit budget
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EditBudget:
    """How much a single change — and optionally a whole run — may touch."""

    max_files: int = 5
    max_lines: int = 200  # added + removed content lines, per change
    max_total_lines: Optional[int] = None  # cumulative across a run, if set


def diff_stats(diff: str) -> Dict[str, int]:
    """Count files and content lines a unified diff changes.

    File and hunk headers (``+++``/``---``/``@@``) are excluded, so ``changed``
    reflects real content added or removed, not diff framing.
    """
    added = removed = 0
    for line in diff.splitlines():
        if line.startswith("+++") or line.startswith("---") or line.startswith("@@"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return {
        "files": len(paths_in_diff(diff)),
        "added": added,
        "removed": removed,
        "changed": added + removed,
    }


def edit_budget_reason(
    diff: str, budget: EditBudget, *, spent_lines: int = 0
) -> Optional[str]:
    """Return why *diff* is over budget, or ``None`` if it fits.

    *spent_lines* is the running total already changed in this session, for the
    optional annealed whole-run cap.
    """
    s = diff_stats(diff)
    if s["files"] > budget.max_files:
        return f"touches {s['files']} files, over the budget of {budget.max_files}"
    if s["changed"] > budget.max_lines:
        return (
            f"changes {s['changed']} lines, over the per-change budget of "
            f"{budget.max_lines}"
        )
    if (
        budget.max_total_lines is not None
        and spent_lines + s["changed"] > budget.max_total_lines
    ):
        return (
            f"would bring the run to {spent_lines + s['changed']} changed lines, "
            f"over the run budget of {budget.max_total_lines}"
        )
    return None


# ---------------------------------------------------------------------------
# One-step rollback
# ---------------------------------------------------------------------------


def snapshot_paths(paths: Sequence[str], *, root: str = ".") -> Dict[str, Optional[bytes]]:
    """Capture the current bytes of *paths* (``None`` for one that does not exist)."""
    snap: Dict[str, Optional[bytes]] = {}
    for p in paths:
        fp = os.path.join(root, p)
        if os.path.exists(fp):
            with open(fp, "rb") as fh:
                snap[p] = fh.read()
        else:
            snap[p] = None
    return snap


def restore_snapshot(snapshot: Dict[str, Optional[bytes]], *, root: str = ".") -> None:
    """Restore files to a :func:`snapshot_paths` snapshot (one-step rollback).

    A path captured as ``None`` (it did not exist) is removed if the change
    created it; any other path is rewritten to its captured bytes.
    """
    for p, data in snapshot.items():
        fp = os.path.join(root, p)
        if data is None:
            if os.path.exists(fp):
                os.remove(fp)
            continue
        parent = os.path.dirname(fp)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(fp, "wb") as fh:
            fh.write(data)


# ---------------------------------------------------------------------------
# Held-out benchmarks
# ---------------------------------------------------------------------------


def run_held_out(execute: Execute, checks: Sequence[Proof]) -> Optional[str]:
    """Run every held-out check; return the first failure's reason, or ``None``."""
    for chk in checks:
        code, _out = execute(chk.command)
        if code != chk.expect_exit:
            return (
                f"held-out check `{chk.command}` exited {code} "
                f"(expected {chk.expect_exit})"
            )
    return None


class BenchmarkGate(ProofGate):
    """A :class:`ProofGate` that also requires a held-out benchmark set.

    ``judge`` runs the claim's own proof through the independent verifier exactly
    as the base gate does, then runs the held-out checks through the same
    sandboxed ``execute``. A verified verdict is **downgraded to refuted** if any
    held-out check fails, so the proposer's single proof can never be the whole
    story. It only ever tightens the verdict.
    """

    def __init__(
        self,
        runner: ProofRunner,
        verifier: Identity,
        *,
        execute: Execute,
        held_out: Sequence[Proof] = (),
    ) -> None:
        super().__init__(runner, verifier)
        self._execute = execute
        self._held_out = tuple(held_out)

    @classmethod
    def from_execute(
        cls, execute: Execute, verifier: Identity, *, held_out: Sequence[Proof] = ()
    ) -> "BenchmarkGate":
        return cls(make_runner(execute), verifier, execute=execute, held_out=held_out)

    def judge(self, claim, *, ts=None) -> dict:
        result = super().judge(claim, ts=ts)
        if result.get("outcome") == "verified" and self._held_out:
            reason = run_held_out(self._execute, self._held_out)
            if reason is not None:
                result["outcome"] = "refuted"
                result["held_out_failure"] = reason
        return result


# ---------------------------------------------------------------------------
# The guarded attempt
# ---------------------------------------------------------------------------


def run_guarded_improvement(
    proposal: Proposal,
    *,
    gate: ProofGate,
    proposer: Identity,
    budget: EditBudget = EditBudget(),
    root: str = ".",
    publish: Optional[Publisher] = None,
    ledger: Optional[FitnessLedger] = None,
    spent_lines: int = 0,
    now=time.time,
) -> AttemptOutcome:
    """Run one attempt with the edit budget, rollback, and held-out gate applied.

    The budget is checked before anything is applied (an over-budget change is
    ``REFUSED``, nothing touched). The touched files are snapshotted, the change
    runs through the gate — pass a :class:`BenchmarkGate` to add the held-out
    set — and if the independent verdict is anything but verified the snapshot is
    restored, so only a verified change survives in the tree.
    """
    reason = edit_budget_reason(proposal.draft.diff, budget, spent_lines=spent_lines)
    if reason is not None:
        outcome = AttemptOutcome(
            problem=proposal.improvement.problem,
            outcome=REFUSED,
            verified=False,
            reason=f"edit budget: {reason}",
            proposer=proposer.agent_id,
            verifier=gate.verifier_id,
            ts=int(now()),
            touches=tuple(proposal.improvement.touches),
        )
        if ledger is not None:
            ledger.record(outcome)
        return outcome

    snap = snapshot_paths(proposal.improvement.touches, root=root)
    outcome = run_improvement(
        proposal.improvement,
        proposer=proposer,
        gate=gate,
        implement=proposal.implement,
        publish=publish,
        ledger=ledger,
        now=now,
    )
    if not outcome.verified:
        restore_snapshot(snap, root=root)
    return outcome


__all__ = [
    "EditBudget",
    "diff_stats",
    "edit_budget_reason",
    "snapshot_paths",
    "restore_snapshot",
    "run_held_out",
    "BenchmarkGate",
    "run_guarded_improvement",
]
