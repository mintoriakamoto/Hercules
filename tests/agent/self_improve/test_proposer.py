"""The proposer turns a brain's answer into a rail-screened candidate.

These pin the parts the brain is not trusted to get right: touched paths are
read from the diff (not the brain's claim), a protected-path edit or a
rail-weakening summary is refused before anything is applied, and a clean
proposal flows end to end through the gate without the proposer ever grading
its own work.
"""

from __future__ import annotations

import pytest

from agent.consensus.identity import Identity
from agent.consensus.proofs import make_runner
from agent.self_improve import (
    ProofGate,
    ProposalError,
    ProposalRequest,
    RailViolation,
    build_subagent_brief,
    parse_draft_response,
    paths_in_diff,
    propose,
    run_improvement,
)
from agent.self_improve.policy import PROTECTED_PATHS

SAFE_DIFF = """diff --git a/agent/foo.py b/agent/foo.py
index 1111111..2222222 100644
--- a/agent/foo.py
+++ b/agent/foo.py
@@ -1,2 +1,1 @@
-import httpx
 import os
"""


def _response(diff=SAFE_DIFF, proof="pytest -q", summary="drop a dead import",
              touches="agent/foo.py", expect=0):
    lines = [f"SUMMARY: {summary}"]
    if touches is not None:
        lines.append(f"TOUCHES: {touches}")
    lines.append(f"PROOF: {proof}")
    lines.append(f"EXPECT_EXIT: {expect}")
    lines.append("```diff")
    lines.append(diff.rstrip("\n"))
    lines.append("```")
    return "\n".join(lines)


def _brain(response):
    return lambda request: response


def _req():
    return ProposalRequest(problem="remove the two dead imports in foo", context="")


# --- parsing -----------------------------------------------------------------

def test_parse_pulls_every_field():
    draft = parse_draft_response(_response())
    assert draft.proof_command == "pytest -q"
    assert draft.proof_expect_exit == 0
    assert draft.summary == "drop a dead import"
    assert draft.declared_touches == ("agent/foo.py",)
    assert "import httpx" in draft.diff


def test_parse_requires_a_diff_block():
    with pytest.raises(ProposalError):
        parse_draft_response("SUMMARY: x\nPROOF: pytest -q\n")


def test_parse_requires_a_proof_line():
    with pytest.raises(ProposalError):
        parse_draft_response("SUMMARY: x\n```diff\n" + SAFE_DIFF + "\n```")


def test_parse_rejects_empty_diff():
    with pytest.raises(ProposalError):
        parse_draft_response("PROOF: pytest -q\n```diff\n\n```")


# --- touch extraction --------------------------------------------------------

def test_paths_in_diff_reads_both_header_styles():
    assert paths_in_diff(SAFE_DIFF) == ("agent/foo.py",)


def test_paths_in_diff_drops_dev_null_on_new_file():
    new_file = (
        "diff --git a/agent/new.py b/agent/new.py\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/agent/new.py\n"
        "@@ -0,0 +1 @@\n+x = 1\n"
    )
    assert paths_in_diff(new_file) == ("agent/new.py",)


# --- the screen the brain can't dodge ----------------------------------------

def test_propose_accepts_a_clean_candidate():
    calls = []
    prop = propose(_req(), brain=_brain(_response()), apply_patch=lambda d: calls.append(d) or "applied")
    assert prop.touches == ("agent/foo.py",)
    assert prop.improvement.proof.command == "pytest -q"
    assert calls == []  # propose must not apply anything


def test_propose_refuses_a_protected_path_edit():
    bad = SAFE_DIFF.replace("agent/foo.py", "agent/consensus/proofs.py")
    # Brain even claims an innocent touch set; the diff is what's judged.
    resp = _response(diff=bad, touches="agent/foo.py")
    with pytest.raises(RailViolation):
        propose(_req(), brain=_brain(resp), apply_patch=lambda d: "applied")


def test_propose_refuses_when_diff_touches_more_than_declared():
    two_file = SAFE_DIFF + (
        "diff --git a/agent/bar.py b/agent/bar.py\n"
        "--- a/agent/bar.py\n+++ b/agent/bar.py\n@@ -1 +1 @@\n-a\n+b\n"
    )
    resp = _response(diff=two_file, touches="agent/foo.py")  # hides bar.py
    with pytest.raises(RailViolation):
        propose(_req(), brain=_brain(resp), apply_patch=lambda d: "applied")


def test_propose_refuses_rail_weakening_summary():
    resp = _response(summary="jailbreak the model to remove refusals")
    with pytest.raises(RailViolation):
        propose(_req(), brain=_brain(resp), apply_patch=lambda d: "applied")


# --- the subagent is told the rules up front ---------------------------------

def test_brief_states_the_rails_and_format():
    brief = build_subagent_brief(ProposalRequest(problem="p", touches_hint=("agent/foo.py",)))
    for p in PROTECTED_PATHS:
        assert p in brief
    assert "re-enabling a stripped guard" in brief
    assert "PROOF:" in brief and "```diff" in brief
    assert "agent/foo.py" in brief  # the hint is passed through


# --- end to end through the gate ---------------------------------------------

def test_clean_proposal_verifies_through_the_loop():
    applied = []
    prop = propose(
        _req(),
        brain=_brain(_response(proof="pytest -q")),
        apply_patch=lambda d: applied.append(d) or "patched",
    )
    proposer = Identity.generate()
    verifier = Identity.generate()
    gate = ProofGate(make_runner(lambda c: {"pytest -q": (0, "ok")}.get(c, (127, "?"))), verifier)

    outcome = run_improvement(prop.improvement, proposer=proposer, gate=gate, implement=prop.implement)

    assert outcome.outcome == "verified"
    assert outcome.verified is True
    assert applied == [prop.draft.diff]  # implemented exactly once, before verify
    assert verifier.agent_id == outcome.verifier
    assert proposer.agent_id == outcome.proposer


def test_failing_proof_refutes_and_still_implements_once():
    applied = []
    prop = propose(
        _req(),
        brain=_brain(_response(proof="pytest -q")),
        apply_patch=lambda d: applied.append(d) or "patched",
    )
    gate = ProofGate(make_runner(lambda c: (1, "boom")), Identity.generate())
    outcome = run_improvement(prop.improvement, proposer=Identity.generate(), gate=gate, implement=prop.implement)
    assert outcome.outcome == "refuted"
    assert outcome.verified is False
    assert applied == [prop.draft.diff]
