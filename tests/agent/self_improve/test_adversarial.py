"""Adversarial gate (item 5): a disprove-it screen and a second-identity judge.

These pin that the two additions only ever *tighten* a verdict. A disproof that
finds a counterexample pulls a judge-confirmed ``verified`` down to ``refuted``,
and can never manufacture one where the judges did not confirm. A second judge
replaying through a sandbox where the proof fails refutes the claim: one dissent
is enough. The consensus invariants — claimant is never its own oracle, a
verdict is derived not asserted — are inherited intact.
"""

from __future__ import annotations

import pytest

from agent.consensus.identity import Identity
from agent.consensus.proofs import Observation, Proof
from agent.self_improve import (
    AdversarialGate,
    Disproof,
    FitnessLedger,
    Improvement,
    MultiJudgeGate,
    run_disproofs,
    run_improvement,
)


def _improvement(proof_cmd="proof", expect=0):
    return Improvement(
        problem="make foo correct",
        solution_hash="deadbeef",
        proof=Proof(command=proof_cmd, expect_exit=expect),
    )


def _exec(table):
    """command -> (exit, output) from a dict, defaulting unknown commands to 0."""
    return lambda cmd: table.get(cmd, (0, ""))


def _runner(table):
    def _r(cmd):
        exit_code, output = table.get(cmd, (0, ""))
        return Observation(exit_code=exit_code, output_hash=None)
    return _r


# --- Disproof / run_disproofs ------------------------------------------------

def test_disproof_found_counterexample_on_breaks_exit():
    d = Disproof(command="attack", breaks_on_exit=0)
    assert d.found_counterexample(Observation(exit_code=0))
    assert not d.found_counterexample(Observation(exit_code=1))


def test_disproof_honours_nonzero_breaks_on_exit():
    d = Disproof(command="attack", breaks_on_exit=7)
    assert d.found_counterexample(Observation(exit_code=7))
    assert not d.found_counterexample(Observation(exit_code=0))


def test_run_disproofs_none_when_nothing_breaks():
    runner = _runner({"a": (1, ""), "b": (2, "")})
    reason = run_disproofs(runner, [Disproof("a"), Disproof("b")])
    assert reason is None


def test_run_disproofs_returns_first_counterexample():
    runner = _runner({"a": (1, ""), "b": (0, ""), "c": (0, "")})
    reason = run_disproofs(runner, [Disproof("a"), Disproof("b", note="b breaks"), Disproof("c")])
    assert reason is not None
    assert "b breaks" in reason


# --- MultiJudgeGate ----------------------------------------------------------

def test_two_judges_both_confirm_a_passing_proof():
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = MultiJudgeGate.from_execute(_exec({"proof": (0, "")}), v1, extra_judges=[v2])
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "verified"
    assert set(result["judges"]) == {v1.agent_id, v2.agent_id}
    assert result["verifiers"] == 2


def test_one_dissenting_judge_refutes():
    # Second judge runs the proof in a sandbox where it fails; one dissent sinks it.
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = MultiJudgeGate.from_execute(
        _exec({"proof": (0, "")}),
        v1,
        extra_judges=[v2],
        judge_executes={v2.agent_id: _exec({"proof": (1, "")})},
    )
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "refuted"
    assert v2.agent_id in result["refuted"]


def test_make_claim_rejects_proposer_as_an_extra_judge():
    shared = Identity.generate()
    v1 = Identity.generate()
    gate = MultiJudgeGate.from_execute(_exec({"proof": (0, "")}), v1, extra_judges=[shared])
    with pytest.raises(ValueError):
        gate.make_claim(shared, _improvement(), ts=1)


def test_make_claim_rejects_proposer_as_primary_verifier():
    v1 = Identity.generate()
    gate = MultiJudgeGate.from_execute(_exec({"proof": (0, "")}), v1, extra_judges=[Identity.generate()])
    with pytest.raises(ValueError):
        gate.make_claim(v1, _improvement(), ts=1)


def test_distinct_judges_enforced_at_construction():
    v1 = Identity.generate()
    with pytest.raises(ValueError):
        MultiJudgeGate.from_execute(_exec({"proof": (0, "")}), v1, extra_judges=[v1])


# --- AdversarialGate: disprove-it screen -------------------------------------

def test_disproof_downgrades_verified_to_refuted():
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (0, ""), "attack": (0, "")}),  # proof passes, attack breaks it
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack", note="reproduces the bug")],
    )
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "refuted"
    assert result["verified"] is False
    assert "reproduces the bug" in result["disproof_reason"]
    assert result["stake_delta"] <= 0.0


def test_disproofs_that_do_not_break_leave_verified():
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (0, ""), "attack": (1, "")}),  # attack fails to break it
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack")],
    )
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "verified"
    assert "disproof_reason" not in result


def test_disproof_cannot_upgrade_an_unverified_claim():
    # Proof fails -> refuted; a disproof that "would pass" must not create a verdict.
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (1, ""), "attack": (1, "")}),
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack")],
    )
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "refuted"
    assert "disproof_reason" not in result


def test_adversary_runner_isolated_from_proof_runner():
    # The disproof runs through its own adversary sandbox, not the proof runner.
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (0, "")}),               # proof sandbox: no "attack" entry -> 0
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack")],
        adversary_execute=_exec({"attack": (1, "")}),  # adversary sandbox: attack fails to break
    )
    imp = _improvement()
    result = gate.judge(gate.make_claim(proposer, imp, ts=1), ts=1)
    assert result["outcome"] == "verified"


# --- end-to-end through the harness ------------------------------------------

def test_adversarial_gate_verifies_clean_fix_end_to_end():
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (0, ""), "attack": (1, "")}),
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack")],
    )
    published = []
    outcome = run_improvement(
        _improvement(),
        proposer=proposer,
        gate=gate,
        implement=lambda imp: "applied",
        publish=lambda imp, res: published.append("pr") or "pr-1",
        now=lambda: 1,
    )
    assert outcome.outcome == "verified"
    assert outcome.verified is True
    assert published == ["pr"]


def test_adversarial_refutation_blocks_publish_end_to_end(tmp_path):
    ledger = FitnessLedger(str(tmp_path / "ledger.jsonl"))
    proposer, v1, v2 = Identity.generate(), Identity.generate(), Identity.generate()
    gate = AdversarialGate.from_execute(
        _exec({"proof": (0, ""), "attack": (0, "")}),  # judges confirm, adversary breaks it
        v1,
        extra_judges=[v2],
        disproofs=[Disproof("attack", note="counterexample")],
    )
    published = []
    outcome = run_improvement(
        _improvement(),
        proposer=proposer,
        gate=gate,
        implement=lambda imp: "applied",
        publish=lambda imp, res: published.append("pr") or "pr-1",
        ledger=ledger,
        now=lambda: 1,
    )
    assert outcome.outcome == "refuted"
    assert outcome.verified is False
    assert published == []
    assert ledger.summary()["refuted"] == 1
