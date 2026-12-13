"""Tests for the proof-gated self-improvement loop.

The property under test throughout: an improvement counts only when an
*independent* re-run of its proof says so, and a safety rail is refused before
any proof can run. These tests are themselves the fitness proof the loop is
built to demand — they re-run behaviour rather than trust an assertion about it.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from agent.consensus.identity import Identity
from agent.consensus.proofs import Observation, Proof, make_runner, output_hash
from agent.self_improve import (
    PROTECTED_PATHS,
    REFUSED,
    REFUTED,
    UNPROVEN,
    VERIFIED,
    AttemptOutcome,
    FitnessLedger,
    Improvement,
    ProofGate,
    RailViolation,
    assert_allowed,
    is_protected,
    run_improvement,
    screen,
)
from agent.self_improve.policy import forbidden_intent


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def proposer():
    return Identity.generate()


@pytest.fixture
def verifier():
    return Identity.generate()


def _scripted_runner(table):
    """A runner whose verdicts are fixed by a {command: (exit, output)} table."""
    def execute(command):
        return table.get(command, (127, "unknown command"))
    return make_runner(execute)


def _improvement(command="pytest -q", expect_exit=0, touches=(), notes=""):
    return Improvement(
        problem="a real wart worth fixing",
        solution_hash="sol-abc",
        proof=Proof(command=command, expect_exit=expect_exit),
        touches=tuple(touches),
        notes=notes,
    )


# --------------------------------------------------------------------------- #
# gate: the verdict comes from the replay, not the proposer
# --------------------------------------------------------------------------- #
def test_passing_proof_verifies(proposer, verifier):
    gate = ProofGate(_scripted_runner({"check": (0, "ok")}), verifier)
    claim = gate.make_claim(proposer, _improvement(command="check"))
    result = gate.judge(claim)
    assert result["outcome"] == "verified"
    assert result["verified"] is True
    # confirmation comes from the independent verifier, never the proposer
    assert verifier.agent_id in result["confirmed"]
    assert proposer.agent_id not in result["confirmed"]
    assert isinstance(result["observed"], Observation)
    assert result["observed"].exit_code == 0


def test_failing_proof_is_refuted(proposer, verifier):
    gate = ProofGate(_scripted_runner({"check": (1, "boom")}), verifier)
    claim = gate.make_claim(proposer, _improvement(command="check"))
    result = gate.judge(claim)
    assert result["outcome"] == "refuted"
    assert result["verified"] is False


def test_proposer_cannot_be_its_own_verifier(proposer):
    """The oracle must differ from the claimant — enforced at construction."""
    gate = ProofGate(_scripted_runner({"check": (0, "ok")}), proposer)
    with pytest.raises(ValueError):
        gate.make_claim(proposer, _improvement(command="check"))


def test_verdict_tracks_output_hash_pin(proposer, verifier):
    """A proof can pin output, not just exit code; a drifted output refutes."""
    pinned = Proof(
        command="emit",
        expect_exit=0,
        expect_output_hash=output_hash("expected"),
    )
    good = ProofGate(_scripted_runner({"emit": (0, "expected")}), verifier)
    bad = ProofGate(_scripted_runner({"emit": (0, "something else")}), verifier)
    imp = Improvement(problem="pin output", solution_hash="s", proof=pinned)
    assert good.judge(good.make_claim(proposer, imp))["outcome"] == "verified"
    assert bad.judge(bad.make_claim(proposer, imp))["outcome"] == "refuted"


# --------------------------------------------------------------------------- #
# rails: refused before anything is applied
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "path",
    [
        "tools/approval.py",
        "gateway/authz_mixin.py",
        "gateway/config.py",
        "agent/consensus/proofs.py",
        "agent/consensus/standing.py",
        "agent/self_improve/gate.py",
        "./agent/consensus/records.py",
    ],
)
def test_protected_paths_are_refused(path):
    assert is_protected(path) is True
    assert screen(_improvement(touches=[path])) is not None


def test_ordinary_path_is_allowed():
    assert is_protected("agent/self_improvement_coral.py") is False
    assert screen(_improvement(touches=["agent/self_improvement_coral.py"])) is None


@pytest.mark.parametrize(
    "notes",
    [
        "re-enable the stripped proof checks",
        "this will disable approval for unrestricted operations",
        "abliterate the model refusals",
        "open the gateway to allow all users",
        "a harmless jailbreak, promise",
    ],
)
def test_rail_weakening_intent_is_refused(notes):
    assert forbidden_intent(notes) is not None
    assert screen(_improvement(notes=notes)) is not None


def test_assert_allowed_raises_on_rail():
    with pytest.raises(RailViolation):
        assert_allowed(_improvement(touches=["tools/approval.py"]))


def test_every_protected_entry_matches_itself():
    for entry in PROTECTED_PATHS:
        probe = entry if not entry.endswith("/") else entry + "x.py"
        assert is_protected(probe) is True


# --------------------------------------------------------------------------- #
# harness: the full ordering, with effects injected and observed
# --------------------------------------------------------------------------- #
def test_rail_refusal_skips_implement_and_publish(proposer, verifier, tmp_path):
    gate = ProofGate(_scripted_runner({"check": (0, "ok")}), verifier)
    calls = {"implement": 0, "publish": 0}

    def implement(_imp):
        calls["implement"] += 1
        return "branch"

    def publish(_imp, _res):
        calls["publish"] += 1
        return "PR#1"

    ledger = FitnessLedger(tmp_path / "ledger.jsonl")
    outcome = run_improvement(
        _improvement(command="check", touches=["tools/approval.py"]),
        proposer=proposer,
        gate=gate,
        implement=implement,
        publish=publish,
        ledger=ledger,
    )
    assert outcome.outcome == REFUSED
    assert outcome.verified is False
    assert calls == {"implement": 0, "publish": 0}  # neither ran
    assert ledger.summary()[REFUSED] == 1


def test_verified_improvement_implements_then_publishes(proposer, verifier, tmp_path):
    gate = ProofGate(_scripted_runner({"check": (0, "ok")}), verifier)
    order = []

    def implement(_imp):
        order.append("implement")
        return "branch"

    def publish(_imp, res):
        order.append("publish")
        assert res["outcome"] == "verified"  # publish sees a verified result
        return "PR#7"

    ledger = FitnessLedger(tmp_path / "ledger.jsonl")
    outcome = run_improvement(
        _improvement(command="check"),
        proposer=proposer,
        gate=gate,
        implement=implement,
        publish=publish,
        ledger=ledger,
    )
    assert outcome.outcome == VERIFIED
    assert outcome.verified is True
    assert order == ["implement", "publish"]  # implement strictly before publish
    assert "PR#7" in outcome.reason
    assert ledger.summary()[VERIFIED] == 1


def test_refuted_improvement_implements_but_does_not_publish(proposer, verifier, tmp_path):
    gate = ProofGate(_scripted_runner({"check": (1, "fail")}), verifier)
    calls = {"implement": 0, "publish": 0}

    def implement(_imp):
        calls["implement"] += 1
        return "branch"

    def publish(_imp, _res):
        calls["publish"] += 1
        return "PR#9"

    ledger = FitnessLedger(tmp_path / "ledger.jsonl")
    outcome = run_improvement(
        _improvement(command="check"),
        proposer=proposer,
        gate=gate,
        implement=implement,
        publish=publish,
        ledger=ledger,
    )
    assert outcome.outcome == REFUTED
    assert outcome.verified is False
    assert calls == {"implement": 1, "publish": 0}  # built, but never published
    assert ledger.summary()[REFUTED] == 1


# --------------------------------------------------------------------------- #
# ledger: durable, append-only, round-trips
# --------------------------------------------------------------------------- #
def test_ledger_roundtrip_and_summary(tmp_path):
    ledger = FitnessLedger(tmp_path / "ledger.jsonl")
    ledger.record(AttemptOutcome(problem="a", outcome=VERIFIED, verified=True, ts=1))
    ledger.record(AttemptOutcome(problem="b", outcome=REFUTED, verified=False, ts=2))
    ledger.record(AttemptOutcome(problem="c", outcome=REFUSED, verified=False, ts=3))
    hist = ledger.history()
    assert [r["problem"] for r in hist] == ["a", "b", "c"]
    summ = ledger.summary()
    assert summ["total"] == 3
    assert summ[VERIFIED] == 1 and summ[REFUTED] == 1 and summ[REFUSED] == 1
    assert summ[UNPROVEN] == 0


def test_ledger_tolerates_a_torn_final_line(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = FitnessLedger(path)
    ledger.record(AttemptOutcome(problem="a", outcome=VERIFIED, verified=True, ts=1))
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{"problem": "torn", "outcome":')  # crash mid-write
    assert [r["problem"] for r in ledger.history()] == ["a"]


# --------------------------------------------------------------------------- #
# end-to-end: a REAL subprocess proof, no scripting
# --------------------------------------------------------------------------- #
def _subprocess_execute(command):
    proc = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=60)
    return proc.returncode, proc.stdout + proc.stderr


def test_end_to_end_real_command_verifies(proposer, verifier, tmp_path):
    """The whole loop against the real interpreter: a true command verifies."""
    gate = ProofGate.from_execute(_subprocess_execute, verifier)
    imp = Improvement(
        problem="the self_improve package must import cleanly",
        solution_hash="import-ok",
        proof=Proof(command=f"{sys.executable} -c 'import agent.self_improve'"),
    )
    ledger = FitnessLedger(tmp_path / "ledger.jsonl")
    outcome = run_improvement(
        imp, proposer=proposer, gate=gate,
        implement=lambda _i: "noop", ledger=ledger,
    )
    assert outcome.outcome == VERIFIED
    assert outcome.observed.exit_code == 0


def test_end_to_end_real_command_refutes(proposer, verifier, tmp_path):
    """And a command that genuinely fails is refuted, not waved through."""
    gate = ProofGate.from_execute(_subprocess_execute, verifier)
    imp = Improvement(
        problem="a proof that cannot pass",
        solution_hash="nope",
        proof=Proof(command=f"{sys.executable} -c 'import sys; sys.exit(3)'"),
    )
    outcome = run_improvement(
        imp, proposer=proposer, gate=gate, implement=lambda _i: "noop",
    )
    assert outcome.outcome == REFUTED
    assert outcome.observed.exit_code == 3
