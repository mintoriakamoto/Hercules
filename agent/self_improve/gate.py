"""The proof gate — the one place an improvement earns the word "verified".

Hercules already has the right primitive in :mod:`agent.consensus.proofs`: a
claim commits to a replayable proof, an *independent* agent replays it, and the
verdict is derived mechanically from what the replay produced. The gate wires
exactly that around a proposed :class:`~agent.self_improve.targets.Improvement`:

    proposer signs a verified_claim (problem + solution + proof)
        -> gate replays the proof through an injected, sandboxed runner
        -> a *verifier identity* (never the proposer) signs the verification
        -> settle() reports verified / refuted / unproven

Two properties come straight from the consensus layer and are not re-implemented
here:

* The runner is injected, so this module never decides where a command runs.
* ``verification`` refuses to sign when the verifier authored the claim, so the
  proposer can never be its own oracle. The gate enforces the same at
  construction, as a second line.

This is new infrastructure built on the intact primitives. It does **not**
re-enable ``delegate_tool._run_proof_checks`` (disabled upstream); it is a
separate gate that uses ``proofs.py`` directly.
"""

from __future__ import annotations

import time
from typing import Optional

from agent.consensus.identity import Identity
from agent.consensus.proofs import (
    Observation,
    ProofRunner,
    make_runner,
    replay,
    settle,
    verification,
    verified_claim,
)
from agent.consensus.records import SignedRecord
from agent.self_improve.targets import (
    REFUTED,
    UNPROVEN,
    VERIFIED,
    Improvement,
)


class ProofGate:
    """Replays an improvement's proof and derives an honest verdict.

    *runner* is the sandboxed re-run (inject the same one delegation uses, or
    adapt any ``command -> (exit, output)`` callable with
    :func:`agent.consensus.proofs.make_runner`). *verifier* is the oracle
    identity; it must differ from whoever proposes, which the constructor and
    the consensus layer both enforce.
    """

    def __init__(self, runner: ProofRunner, verifier: Identity) -> None:
        self._runner = runner
        self._verifier = verifier

    @property
    def verifier_id(self) -> str:
        return self._verifier.agent_id

    @classmethod
    def from_execute(cls, execute, verifier: Identity) -> "ProofGate":
        """Build a gate from a ``command -> (exit_code, output)`` callable."""
        return cls(make_runner(execute), verifier)

    def make_claim(
        self,
        proposer: Identity,
        improvement: Improvement,
        *,
        ts: Optional[int] = None,
    ) -> SignedRecord:
        """Sign the proposer's verified claim for *improvement*."""
        if proposer.agent_id == self._verifier.agent_id:
            raise ValueError(
                "proposer and verifier must be different identities — the "
                "claimant must never be its own oracle"
            )
        return verified_claim(
            proposer,
            problem=improvement.problem,
            solution_hash=improvement.solution_hash,
            proof=improvement.proof,
            ts=int(ts if ts is not None else time.time()),
            stake=improvement.stake,
        )

    def judge(
        self,
        claim: SignedRecord,
        *,
        ts: Optional[int] = None,
    ) -> dict:
        """Replay *claim*'s proof and settle it with an independent verdict.

        Returns the :func:`settle` dict (``outcome`` in verified/refuted/
        unproven, plus the verifier tally and ``stake_delta``) with the
        replayed ``observed`` Observation attached.
        """
        observed: Observation = replay(claim, self._runner)
        vrec = verification(
            self._verifier,
            claim=claim,
            observed=observed,
            ts=int(ts if ts is not None else time.time()),
        )
        result = settle(claim, [vrec])
        result["observed"] = observed
        return result


# The outcome strings settle() uses line up with targets' vocabulary; this map
# is the single place that correspondence is asserted, so a drift in either
# fails loudly rather than silently miscategorising an attempt.
_SETTLE_TO_OUTCOME = {
    "verified": VERIFIED,
    "refuted": REFUTED,
    "unproven": UNPROVEN,
}


def outcome_of(settle_result: dict) -> str:
    """Translate a settle() outcome into a targets outcome string."""
    raw = settle_result.get("outcome")
    if raw not in _SETTLE_TO_OUTCOME:
        raise ValueError(f"unexpected settle outcome: {raw!r}")
    return _SETTLE_TO_OUTCOME[raw]
