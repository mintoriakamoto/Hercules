"""The loop's spine: Propose -> (rail check) -> Implement -> Verify -> Record.

One pass takes a proposed :class:`~agent.self_improve.targets.Improvement` and
drives it through the only ordering that is safe:

1. **Screen** against the safety rails. A proposal that touches protected
   machinery or reads as rail-weakening is refused here — *before* anything is
   applied. No proof can buy its way past this step.
2. **Implement** the change (injected). Making the change is necessary to prove
   it helps, so it happens before verification — but only after the screen.
3. **Verify** by replaying the proof through the gate's independent runner and
   verifier. The proposer never supplies the verdict.
4. **Publish** the externally visible, hard-to-undo step (e.g. open a draft PR)
   *only* when the independent replay verified the claim. Injected, so a run
   with no publisher simply records the verdict and stops.
5. **Record** the attempt to the fitness ledger either way.

Every effect that reaches outside the process — running commands, editing files,
opening PRs — is an injected callable, mirroring how ``proofs.py`` keeps
execution behind an injected runner. The harness itself only sequences and
gates; it opens nothing and merges nothing.
"""

from __future__ import annotations

import time
from typing import Callable, Optional

from agent.consensus.identity import Identity
from agent.self_improve.gate import ProofGate, outcome_of
from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.policy import RailViolation, screen
from agent.self_improve.targets import (
    REFUSED,
    VERIFIED,
    AttemptOutcome,
    Improvement,
)

# implement(improvement) applies the change and returns a short note (e.g. a
# branch name or diff summary). It may raise; a raising implementer aborts the
# attempt without a verdict.
Implementer = Callable[[Improvement], str]

# publish(improvement, settle_result) performs the externally visible step for a
# *verified* improvement (open a draft PR, say) and returns a reference string.
Publisher = Callable[[Improvement, dict], str]


def run_improvement(
    improvement: Improvement,
    *,
    proposer: Identity,
    gate: ProofGate,
    implement: Implementer,
    publish: Optional[Publisher] = None,
    ledger: Optional[FitnessLedger] = None,
    policy_screen: Callable[[Improvement], Optional[str]] = screen,
    now: Callable[[], float] = time.time,
) -> AttemptOutcome:
    """Run one proof-gated improvement attempt. Never raises on a rail hit."""
    ts = int(now())

    # 1. Rails first. A refusal here never reaches implement/verify/publish.
    reason = policy_screen(improvement)
    if reason is not None:
        outcome = AttemptOutcome(
            problem=improvement.problem,
            outcome=REFUSED,
            verified=False,
            reason=reason,
            proposer=proposer.agent_id,
            verifier=gate.verifier_id,
            ts=ts,
            touches=tuple(improvement.touches),
        )
        if ledger is not None:
            ledger.record(outcome)
        return outcome

    # 2. Implement (injected). Done before verification so the proof judges the
    #    real post-change state.
    implement(improvement)

    # 3. Verify via the independent gate — the proposer cannot grade this.
    claim = gate.make_claim(proposer, improvement, ts=ts)
    result = gate.judge(claim, ts=ts)
    outcome_str = outcome_of(result)
    verified = outcome_str == VERIFIED

    # 4. Publish only a verified improvement.
    published_ref = ""
    if verified and publish is not None:
        published_ref = publish(improvement, result)

    reason = f"published {published_ref}" if published_ref else ""
    outcome = AttemptOutcome(
        problem=improvement.problem,
        outcome=outcome_str,
        verified=verified,
        reason=reason,
        proposer=proposer.agent_id,
        verifier=gate.verifier_id,
        observed=result.get("observed"),
        stake_delta=float(result.get("stake_delta", 0.0)),
        ts=ts,
        touches=tuple(improvement.touches),
    )

    # 5. Record either way — the ledger is the evolve step's evidence.
    if ledger is not None:
        ledger.record(outcome)
    return outcome


__all__ = ["run_improvement", "Implementer", "Publisher", "RailViolation"]
