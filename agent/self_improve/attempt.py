"""The production caller: one live self-improvement attempt, end to end.

:func:`agent.self_improve.proposer.propose` and
:func:`agent.self_improve.harness.run_improvement` are the two halves of the
loop. This is the glue that was missing — the single entry point that takes a
problem, asks a live brain for a fix, and drives it through the rail screen, an
independent proof, and (optionally) a publish step, returning one
:class:`~agent.self_improve.targets.AttemptOutcome`.

Every effect is injected, exactly as the lower layers demand:

* *brain* reaches a model (build it with
  :func:`agent.self_improve.brain.make_brain`).
* *apply_patch* edits the working tree (:func:`git_apply_patch` is the real
  adapter; tests pass a fake).
* *execute* runs the proof command in a sandbox (``command -> (exit, output)``);
  the gate replays it under a verifier identity that is never the proposer.
* *publish* is the externally visible, hard-to-undo step, run only on a verified
  outcome; with none, the attempt records the verdict and stops.

A proposal that crosses a safety rail — judged by the paths its diff actually
edits, not by what the brain claimed — is refused before anything is applied and
returns a ``REFUSED`` outcome (recorded, nothing patched) rather than raising.
This module merges nothing and opens nothing on its own; it only sequences the
injected steps.
"""

from __future__ import annotations

import subprocess
import time
from typing import Callable, Optional, Tuple

from agent.consensus.identity import Identity
from agent.self_improve.gate import ProofGate
from agent.self_improve.harness import Publisher, run_improvement
from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.policy import RailViolation
from agent.self_improve.proposer import (
    ApplyPatch,
    Brain,
    ProposalRequest,
    paths_in_diff,
    propose,
)
from agent.self_improve.targets import REFUSED, AttemptOutcome

# execute(command) -> (exit_code, output). The sandboxed proof runner the gate
# replays a claim through; identical in shape to what delegation injects.
Execute = Callable[[str], Tuple[int, str]]


def git_apply_patch(diff: str, *, cwd: Optional[str] = None) -> str:
    """Apply a unified diff to the working tree with ``git apply``.

    Returns a short note on success; raises :class:`RuntimeError` on a non-zero
    exit so a patch that does not apply aborts the attempt without a verdict (the
    harness treats a raising implementer as an abort, not a pass). The diff is
    fed on stdin, so no temp file is left behind.
    """
    if not diff.endswith("\n"):
        diff = diff + "\n"
    proc = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-"],
        input=diff,
        text=True,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git apply failed: {proc.stdout.strip()}")
    return f"applied patch to {len(paths_in_diff(diff))} file(s)"


def attempt_improvement(
    request: ProposalRequest,
    *,
    brain: Brain,
    apply_patch: ApplyPatch,
    execute: Execute,
    publish: Optional[Publisher] = None,
    ledger: Optional[FitnessLedger] = None,
    proposer: Optional[Identity] = None,
    verifier: Optional[Identity] = None,
    now: Callable[[], float] = time.time,
) -> AttemptOutcome:
    """Run one live attempt: propose → screen → implement → verify → record.

    *brain* is asked for a fix; the proposer parses it, derives the touch set
    from the diff, and screens the rails before returning a candidate. A
    rail-crossing proposal returns a ``REFUSED`` outcome (recorded if a *ledger*
    is given, nothing applied) instead of raising. Otherwise the candidate runs
    through :func:`run_improvement` with an independent proposer/verifier pair —
    minted fresh when not supplied; the gate and the consensus layer both refuse
    a verifier equal to the proposer.
    """
    if proposer is None:
        proposer = Identity.generate()
    if verifier is None:
        verifier = Identity.generate()

    try:
        proposal = propose(request, brain=brain, apply_patch=apply_patch)
    except RailViolation as exc:
        outcome = AttemptOutcome(
            problem=request.problem,
            outcome=REFUSED,
            verified=False,
            reason=str(exc),
            proposer=proposer.agent_id,
            verifier=verifier.agent_id,
            ts=int(now()),
            touches=(),
        )
        if ledger is not None:
            ledger.record(outcome)
        return outcome

    gate = ProofGate.from_execute(execute, verifier)
    return run_improvement(
        proposal.improvement,
        proposer=proposer,
        gate=gate,
        implement=proposal.implement,
        publish=publish,
        ledger=ledger,
        now=now,
    )


__all__ = ["Execute", "git_apply_patch", "attempt_improvement"]
