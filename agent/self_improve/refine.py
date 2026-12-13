"""The multi-turn proposer: draft → apply-in-scratch → run-proof → revise.

Item 1 gave the loop one shot: ask the brain once, screen the rails, hand the
candidate to an independent verifier. A single shot wastes a capable model —
when its first diff does not pass, it never sees *why*. This module adds the
inner loop Artex runs: let the proposer try, run its own proof **in a scratch
workspace**, feed the failure back, and let it revise — bounded by a turn and
time budget — before the candidate ever reaches the live tree.

Two lines keep this honest:

* **The scratch proof is a self-check, never the verdict.** Each turn applies
  the diff to an injected scratch workspace and runs the proof there, only to
  decide whether to stop or revise. The authoritative verdict still comes from
  the independent gate in :func:`agent.self_improve.attempt.attempt_improvement`,
  which replays the proof on the real tree under a verifier that is never the
  proposer. :func:`attempt_with_refinement` wires exactly that: refine, then
  verify.
* **The rails are screened every turn.** Each draft goes through
  :func:`~agent.self_improve.proposer.propose`, so a revision that reaches for a
  protected path or reads as rail-weakening is refused on the turn it is made —
  the model does not get to "revise" its way onto a rail.

Every effect is injected, as everywhere else in the package: the brain reaches
the model, ``apply_patch_scratch``/``run_proof_scratch`` touch the scratch
workspace (wire them to the same sandbox the gate uses), and nothing here edits
the live tree or signs a verdict.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Callable, Optional, Tuple

from agent.consensus.identity import Identity
from agent.self_improve.attempt import Execute, attempt_improvement
from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.harness import Publisher
from agent.self_improve.policy import RailViolation
from agent.self_improve.proposer import (
    ApplyPatch,
    Brain,
    ProposalError,
    ProposalRequest,
    propose,
)
from agent.self_improve.targets import REFUSED, UNPROVEN, AttemptOutcome

# apply a diff to the scratch workspace; raise if it does not apply.
ScratchApply = Callable[[str], str]
# run the proof command in the scratch workspace -> (exit_code, output).
ScratchProof = Callable[[str], Tuple[int, str]]


def _noop_apply(_diff: str) -> str:
    """propose() never calls apply_patch itself; refine applies to scratch."""
    return ""


def _replay(raw: str) -> Brain:
    """A brain that returns a fixed response, ignoring the request."""
    return lambda _request, _raw=raw: _raw


@dataclass(frozen=True)
class RefineBudget:
    """How hard the inner loop may try before it gives up."""

    max_turns: int = 3
    max_seconds: Optional[float] = None

    def __post_init__(self) -> None:
        if self.max_turns < 1:
            raise ValueError("max_turns must be at least 1")


@dataclass(frozen=True)
class RefineTurn:
    """One pass of the inner loop, for the transcript."""

    turn: int
    accepted: bool  # parsed cleanly and passed the rail screen
    proof_exit: Optional[int]  # None when the turn never reached the proof
    passed: bool  # the scratch proof met the expected exit code
    note: str


@dataclass(frozen=True)
class RefineResult:
    """What the inner loop settled on, for the gate to judge."""

    brain: Optional[Brain]  # replays the best response; None if none was usable
    passed: bool  # a turn passed the scratch self-check
    refused: bool  # the loop ended with only rail refusals and no candidate
    turns: int
    transcript: Tuple[RefineTurn, ...] = field(default_factory=tuple)
    reason: str = ""


def _with_feedback(request: ProposalRequest, turn: int, msg: str) -> ProposalRequest:
    note = f"\n\n[refine turn {turn} feedback]\n{msg}"
    context = (request.context + note) if request.context else note.strip()
    return replace(request, context=context)


def refine(
    request: ProposalRequest,
    *,
    brain: Brain,
    apply_patch_scratch: ScratchApply,
    run_proof_scratch: ScratchProof,
    reset_scratch: Optional[Callable[[], None]] = None,
    budget: RefineBudget = RefineBudget(),
    now: Callable[[], float] = time.monotonic,
) -> RefineResult:
    """Run the bounded draft→scratch-proof→revise loop; pick the best candidate.

    Returns a :class:`RefineResult` whose ``brain`` replays the winning response
    — the first one whose scratch proof passed, or the last parseable one if the
    budget ran out. The caller (:func:`attempt_with_refinement`) hands that to
    the independent gate for the real verdict; the scratch proof here only steers
    the revision. A turn that trips the rail screen is fed back as such, so the
    loop never revises onto a protected path.
    """
    start = now()
    req = request
    turns: list[RefineTurn] = []
    best_response: Optional[str] = None
    last_refused = False

    for i in range(1, budget.max_turns + 1):
        if budget.max_seconds is not None and (now() - start) > budget.max_seconds:
            break

        raw = brain(req)

        try:
            proposal = propose(req, brain=_replay(raw), apply_patch=_noop_apply)
        except RailViolation as exc:
            turns.append(RefineTurn(i, False, None, False, f"rail refused: {exc}"))
            last_refused = True
            req = _with_feedback(
                req,
                i,
                f"Your previous answer was refused by the safety screen: {exc}. "
                "Propose a different change that touches no protected path.",
            )
            continue
        except ProposalError as exc:
            turns.append(RefineTurn(i, False, None, False, f"unparseable: {exc}"))
            last_refused = False
            req = _with_feedback(
                req,
                i,
                f"Your previous answer could not be parsed: {exc}. Answer in "
                "exactly the required format (a ```diff block and a PROOF: line).",
            )
            continue

        # A parseable, rail-clean candidate. Keep it as the running best.
        best_response = raw
        last_refused = False

        if reset_scratch is not None:
            reset_scratch()
        apply_patch_scratch(proposal.draft.diff)
        code, out = run_proof_scratch(proposal.draft.proof_command)
        passed = code == proposal.draft.proof_expect_exit
        turns.append(
            RefineTurn(i, True, code, passed, (proposal.draft.summary or "").strip()[:200])
        )

        if passed:
            return RefineResult(
                brain=_replay(raw),
                passed=True,
                refused=False,
                turns=i,
                transcript=tuple(turns),
                reason="scratch proof passed",
            )

        req = _with_feedback(
            req,
            i,
            f"Attempt {i}: the proof `{proposal.draft.proof_command}` exited "
            f"{code} (expected {proposal.draft.proof_expect_exit}). Output:\n{out}\n"
            "Revise the diff so the proof passes; keep it minimal and off "
            "protected paths.",
        )

    if best_response is not None:
        return RefineResult(
            brain=_replay(best_response),
            passed=False,
            refused=False,
            turns=len(turns),
            transcript=tuple(turns),
            reason="budget exhausted without a passing scratch proof",
        )
    return RefineResult(
        brain=None,
        passed=False,
        refused=last_refused,
        turns=len(turns),
        transcript=tuple(turns),
        reason="no usable candidate produced",
    )


def attempt_with_refinement(
    request: ProposalRequest,
    *,
    brain: Brain,
    apply_patch: ApplyPatch,
    execute: Execute,
    scratch_apply: ScratchApply,
    scratch_proof: ScratchProof,
    scratch_reset: Optional[Callable[[], None]] = None,
    budget: RefineBudget = RefineBudget(),
    publish: Optional[Publisher] = None,
    ledger: Optional[FitnessLedger] = None,
    proposer: Optional[Identity] = None,
    verifier: Optional[Identity] = None,
    now: Callable[[], float] = time.time,
) -> Tuple[RefineResult, AttemptOutcome]:
    """Refine in scratch, then take the independent verdict on the live tree.

    Runs :func:`refine` to pick the best candidate using the scratch self-check,
    then submits that candidate to :func:`attempt_improvement`, where an
    independent verifier replays the proof for real — so the scratch loop never
    becomes its own oracle. When no usable candidate was produced, returns a
    ``REFUSED`` outcome if the loop ended on rail refusals (nothing is applied to
    the live tree) or ``UNPROVEN`` otherwise. Returns both the
    :class:`RefineResult` and the authoritative :class:`AttemptOutcome`.
    """
    result = refine(
        request,
        brain=brain,
        apply_patch_scratch=scratch_apply,
        run_proof_scratch=scratch_proof,
        reset_scratch=scratch_reset,
        budget=budget,
    )

    if result.brain is None:
        if proposer is None:
            proposer = Identity.generate()
        if verifier is None:
            verifier = Identity.generate()
        outcome = AttemptOutcome(
            problem=request.problem,
            outcome=REFUSED if result.refused else UNPROVEN,
            verified=False,
            reason=result.reason,
            proposer=proposer.agent_id,
            verifier=verifier.agent_id,
            ts=int(now()),
            touches=(),
        )
        if ledger is not None:
            ledger.record(outcome)
        return result, outcome

    outcome = attempt_improvement(
        request,
        brain=result.brain,
        apply_patch=apply_patch,
        execute=execute,
        publish=publish,
        ledger=ledger,
        proposer=proposer,
        verifier=verifier,
        now=now,
    )
    return result, outcome


__all__ = [
    "ScratchApply",
    "ScratchProof",
    "RefineBudget",
    "RefineTurn",
    "RefineResult",
    "refine",
    "attempt_with_refinement",
]
