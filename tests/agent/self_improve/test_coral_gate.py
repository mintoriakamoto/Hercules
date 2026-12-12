"""CORAL's apply path is gated on an independent proof.

Before this wiring, ``apply_improvement`` flipped ``applied = True`` on a
caller-asserted ``improvement_ratio`` with no re-run. These tests pin the new
contract: an improvement is applied only when an independent verifier replays
its proof and it passes — and is refused outright with no proof or no gate.
"""

from __future__ import annotations

import pytest

from agent.consensus.identity import Identity
from agent.consensus.proofs import make_runner
from agent.self_improve import ProofGate
from agent.self_improvement_coral import (
    ImprovementType,
    SelfImprovementEngine,
)


@pytest.fixture
def engine(tmp_path):
    return SelfImprovementEngine(hercules_home=tmp_path)


def _proposed(engine, skill="read_file"):
    """Seed metrics and return a real proposed improvement."""
    engine.record_execution(skill, success=True, latency_ms=10.0)
    engine.record_execution(skill, success=False, latency_ms=20.0)
    imp = engine.propose_improvement(
        skill_name=skill,
        improvement_type=ImprovementType.RELIABILITY,
        description="handle the empty-input edge case",
        expected_ratio=1.2,
        confidence=0.7,
    )
    assert imp is not None
    return imp


def _gate(table):
    """A gate whose verdicts are fixed by a {command: (exit, output)} table,
    with proposer and verifier as distinct identities."""
    verifier = Identity.generate()
    proposer = Identity.generate()
    runner = make_runner(lambda c: table.get(c, (127, "unknown")))
    return ProofGate(runner, verifier), proposer


def test_apply_refused_without_a_proof(engine):
    imp = _proposed(engine)
    gate, proposer = _gate({})
    result = engine.apply_improvement(imp.skill_name, imp, gate=gate, proposer=proposer)
    assert result["applied"] is False
    assert result["outcome"] == "refused"
    assert imp.applied is False


def test_apply_refused_without_a_gate(engine):
    imp = _proposed(engine)
    imp.proof_command = "check"
    result = engine.apply_improvement(imp.skill_name, imp)  # no gate/proposer
    assert result["applied"] is False
    assert result["outcome"] == "refused"
    assert imp.applied is False


def test_apply_verifies_and_persists_on_passing_proof(engine, tmp_path):
    imp = _proposed(engine)
    imp.proof_command = "check"
    gate, proposer = _gate({"check": (0, "ok")})

    result = engine.apply_improvement(imp.skill_name, imp, gate=gate, proposer=proposer)
    assert result["applied"] is True
    assert result["outcome"] == "verified"
    assert imp.applied is True

    # Persisted: a fresh engine on the same home sees the applied version.
    fresh = SelfImprovementEngine(hercules_home=tmp_path)
    profile = fresh._load_or_create_profile(imp.skill_name)
    assert profile.current_version == imp.version
    applied = [i for i in profile.improvements if i.version == imp.version and i.applied]
    assert applied, "the verified improvement should persist as applied"
    assert applied[0].proof_command == "check"  # proof fields round-trip


def test_apply_refused_when_proof_fails(engine):
    imp = _proposed(engine)
    imp.proof_command = "check"
    gate, proposer = _gate({"check": (1, "boom")})

    result = engine.apply_improvement(imp.skill_name, imp, gate=gate, proposer=proposer)
    assert result["applied"] is False
    assert result["outcome"] == "refuted"
    assert imp.applied is False


def test_expect_exit_other_than_zero(engine):
    imp = _proposed(engine)
    imp.proof_command = "check"
    imp.proof_expect_exit = 2  # this proof passes on exit 2
    gate, proposer = _gate({"check": (2, "deliberate")})
    result = engine.apply_improvement(imp.skill_name, imp, gate=gate, proposer=proposer)
    assert result["applied"] is True
    assert result["outcome"] == "verified"
