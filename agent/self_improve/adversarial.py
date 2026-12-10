"""Item 5 — make the gate adversarial: try to *disprove* a change, and judge it
with more than one independent identity.

The proof a proposer ships with its change is one it chose, so it is chosen to
pass. :class:`~agent.self_improve.gate.ProofGate` already refuses to let the
proposer grade itself, but a single verifier replaying a single
proposer-selected command is still a confirmation-only screen. Two things harden
it, both built straight on the intact consensus primitives in
:mod:`agent.consensus.proofs`:

* **A disprove-it screen.** Alongside the proof that must *pass*, the operator
  supplies *disproofs* — adversarial commands that try to *break* the change.
  A disproof the proposer does not author and cannot soften. If any disproof
  finds a counterexample, the verdict is pulled down to ``refuted``. It only
  ever tightens: it can turn a ``verified`` into a ``refuted``, never the
  reverse.

* **A second-identity judge.** ``settle`` already tallies one vote per distinct
  verifier and treats a *single* refutation as disqualifying. Running the proof
  through two or more independent judge identities, each signing its own
  observation, means a change stands only if every judge confirms and none
  refutes — so a flaky proof (judges handed different sandboxes disagree) or a
  tampered verification (``is_self_consistent`` catches a verdict that does not
  match its own recorded run) sinks the claim instead of passing it.

Neither path can *raise* a verdict, reach a protected rail, or let a claimant
judge itself — those invariants live in :mod:`agent.consensus.proofs` and
:mod:`agent.self_improve.policy` and are not re-implemented or relaxed here.
Because :class:`AdversarialGate` is a :class:`ProofGate`, it drops into
``run_improvement`` and ``run_guarded_improvement`` wherever a gate is expected.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from agent.consensus.identity import Identity
from agent.consensus.proofs import (
    Observation,
    ProofRunner,
    make_runner,
    replay,
    settle,
    stake_at_risk,
    verification,
)
from agent.consensus.records import SignedRecord
from agent.self_improve.gate import ProofGate


@dataclass(frozen=True)
class Disproof:
    """An adversarial command that *tries to break* a change.

    ``breaks_on_exit`` is the exit code that means the adversary succeeded in
    reproducing the problem — i.e. the change did not actually hold. If a run
    exits with that code, the claim is refuted. Any other exit means the attack
    failed to break it and the disproof passes. The default (0) matches the
    common "the reproduction ran and demonstrated the bug" convention, but it is
    declared explicitly so no exit-code meaning is assumed.
    """

    command: str
    breaks_on_exit: int = 0
    note: str = ""

    def found_counterexample(self, observed: Observation) -> bool:
        return observed.exit_code == self.breaks_on_exit

    def to_body(self) -> dict:
        return {
            "command": self.command,
            "breaks_on_exit": int(self.breaks_on_exit),
            "note": self.note,
        }

    @classmethod
    def from_body(cls, body: dict) -> "Disproof":
        return cls(
            command=body["command"],
            breaks_on_exit=int(body.get("breaks_on_exit", 0)),
            note=body.get("note", ""),
        )


def run_disproofs(
    runner: ProofRunner,
    disproofs: Sequence[Disproof],
) -> Optional[str]:
    """Run each disproof through *runner*; return the first counterexample.

    Returns a short reason string for the first disproof that breaks the change,
    or ``None`` if every disproof failed to break it. The runner is injected, so
    this never decides where the adversarial command executes — same contract as
    :func:`agent.consensus.proofs.replay`.
    """
    for disproof in disproofs:
        observed = runner(disproof.command)
        if disproof.found_counterexample(observed):
            label = disproof.note or disproof.command
            return f"disproof found a counterexample (exit {observed.exit_code}): {label}"
    return None


def _distinct_ids(identities: Sequence[Identity]) -> None:
    seen: set[str] = set()
    for ident in identities:
        if ident.agent_id in seen:
            raise ValueError("judge identities must be distinct from one another")
        seen.add(ident.agent_id)


class MultiJudgeGate(ProofGate):
    """A proof gate judged by two or more independent identities.

    Each judge replays the claim's proof — through its own runner when one is
    given, otherwise the shared runner — and signs its own observation.
    ``settle`` then requires at least one confirmation and *no* refutations, so
    one dissenting judge is enough to sink the claim. Handing judges distinct
    runners is how a flaky proof is surfaced: a proof that passes in one sandbox
    and fails in another produces a refutation, and the refutation wins.
    """

    def __init__(
        self,
        runner: ProofRunner,
        verifier: Identity,
        *,
        extra_judges: Sequence[Identity] = (),
        judge_runners: Optional[Mapping[str, ProofRunner]] = None,
    ) -> None:
        super().__init__(runner, verifier)
        self._extra_judges = tuple(extra_judges)
        _distinct_ids((verifier, *self._extra_judges))
        self._judge_runners = dict(judge_runners or {})

    @property
    def judge_ids(self) -> tuple[str, ...]:
        return tuple(j.agent_id for j in (self._verifier, *self._extra_judges))

    @classmethod
    def from_execute(  # type: ignore[override]
        cls,
        execute,
        verifier: Identity,
        *,
        extra_judges: Sequence[Identity] = (),
        judge_executes: Optional[Mapping[str, object]] = None,
    ) -> "MultiJudgeGate":
        runners = {
            agent_id: make_runner(fn)  # type: ignore[arg-type]
            for agent_id, fn in (judge_executes or {}).items()
        }
        return cls(
            make_runner(execute),
            verifier,
            extra_judges=extra_judges,
            judge_runners=runners,
        )

    def make_claim(self, proposer: Identity, improvement, *, ts=None) -> SignedRecord:
        if proposer.agent_id in {j.agent_id for j in self._extra_judges}:
            raise ValueError(
                "proposer and verifier must be different identities — the "
                "claimant must never be its own oracle"
            )
        return super().make_claim(proposer, improvement, ts=ts)

    def _runner_for(self, judge: Identity) -> ProofRunner:
        return self._judge_runners.get(judge.agent_id, self._runner)

    def judge(self, claim: SignedRecord, *, ts: Optional[int] = None) -> dict:
        when = int(ts if ts is not None else time.time())
        verifications: list[SignedRecord] = []
        representative: Optional[Observation] = None
        for judge in (self._verifier, *self._extra_judges):
            observed = replay(claim, self._runner_for(judge))
            if representative is None:
                representative = observed
            verifications.append(
                verification(judge, claim=claim, observed=observed, ts=when)
            )
        result = settle(claim, verifications)
        result["observed"] = representative
        result["judges"] = self.judge_ids
        return result


class AdversarialGate(MultiJudgeGate):
    """A multi-judge gate that also runs a disprove-it screen.

    Judging is the multi-judge settle; then, *only if* the claim came back
    verified, the operator-supplied disproofs run. Any counterexample pulls the
    verdict down to ``refuted`` and puts the stake at risk. The screen can only
    tighten a verdict, never create one — a claim no judge confirmed is left
    exactly as the judges settled it.
    """

    def __init__(
        self,
        runner: ProofRunner,
        verifier: Identity,
        *,
        extra_judges: Sequence[Identity] = (),
        disproofs: Sequence[Disproof] = (),
        adversary_runner: Optional[ProofRunner] = None,
        judge_runners: Optional[Mapping[str, ProofRunner]] = None,
    ) -> None:
        super().__init__(
            runner,
            verifier,
            extra_judges=extra_judges,
            judge_runners=judge_runners,
        )
        self._disproofs = tuple(disproofs)
        self._adversary_runner = adversary_runner

    @classmethod
    def from_execute(  # type: ignore[override]
        cls,
        execute,
        verifier: Identity,
        *,
        extra_judges: Sequence[Identity] = (),
        disproofs: Sequence[Disproof] = (),
        adversary_execute=None,
        judge_executes: Optional[Mapping[str, object]] = None,
    ) -> "AdversarialGate":
        runners = {
            agent_id: make_runner(fn)  # type: ignore[arg-type]
            for agent_id, fn in (judge_executes or {}).items()
        }
        return cls(
            make_runner(execute),
            verifier,
            extra_judges=extra_judges,
            disproofs=disproofs,
            adversary_runner=(
                make_runner(adversary_execute) if adversary_execute is not None else None
            ),
            judge_runners=runners,
        )

    def judge(self, claim: SignedRecord, *, ts: Optional[int] = None) -> dict:
        result = super().judge(claim, ts=ts)
        if result.get("outcome") != "verified":
            return result
        reason = run_disproofs(self._adversary_runner or self._runner, self._disproofs)
        if reason is None:
            return result
        # A disproof broke a change the judges confirmed: tighten to refuted.
        result["outcome"] = "refuted"
        result["verified"] = False
        result["disproof_reason"] = reason
        result["refuted"] = sorted({*result.get("refuted", []), "disproof"})
        result["stake_delta"] = -stake_at_risk(claim)
        return result


__all__ = [
    "Disproof",
    "run_disproofs",
    "MultiJudgeGate",
    "AdversarialGate",
]
