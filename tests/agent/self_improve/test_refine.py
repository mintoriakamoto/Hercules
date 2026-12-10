"""The multi-turn proposer (item 2): draft → scratch-proof → revise.

These pin the loop's contract: it stops as soon as its scratch proof passes,
feeds a failing proof's output back into the next prompt, honours the turn
budget, refuses a protected-path revision on the turn it is made — and, above
all, never lets the scratch self-check stand in for the independent verdict:
:func:`attempt_with_refinement` still runs the real gate last, so a candidate
that passes in scratch but fails the independent replay is REFUTED.
"""

from __future__ import annotations

from agent.self_improve import (
    ProposalRequest,
    RefineBudget,
    attempt_with_refinement,
    refine,
)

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
    return "\n".join([
        f"SUMMARY: {summary}",
        f"TOUCHES: {touches}",
        f"PROOF: {proof}",
        f"EXPECT_EXIT: {expect}",
        "```diff",
        diff.rstrip("\n"),
        "```",
    ])


def _req():
    return ProposalRequest(problem="remove a dead import in foo", context="")


def _scripted_brain(responses, seen_prompts=None):
    """Return each response in turn; record the request it was asked with."""
    calls = {"n": 0}

    def brain(request):
        i = calls["n"]
        calls["n"] += 1
        if seen_prompts is not None:
            seen_prompts.append(request.context)
        return responses[min(i, len(responses) - 1)]

    return brain


# --- the inner loop ----------------------------------------------------------


def test_refine_stops_on_first_scratch_pass():
    applied = []
    result = refine(
        _req(),
        brain=_scripted_brain([_response()]),
        apply_patch_scratch=lambda d: applied.append(d) or "ok",
        run_proof_scratch=lambda cmd: (0, "all good"),
    )
    assert result.passed is True
    assert result.turns == 1
    assert len(applied) == 1
    assert result.brain is not None


def test_refine_feeds_failure_back_then_succeeds():
    prompts = []
    # first diff's proof fails, second passes
    brain = _scripted_brain(
        [_response(summary="try one"), _response(summary="try two")], prompts
    )
    exits = iter([1, 0])
    result = refine(
        _req(),
        brain=brain,
        apply_patch_scratch=lambda d: "ok",
        run_proof_scratch=lambda cmd: (next(exits), "boom then fixed"),
        budget=RefineBudget(max_turns=3),
    )
    assert result.passed is True
    assert result.turns == 2
    # the second prompt carried the first turn's failing proof output
    assert "refine turn 1 feedback" in prompts[1]
    assert "exited 1" in prompts[1]


def test_refine_honours_the_turn_budget():
    result = refine(
        _req(),
        brain=_scripted_brain([_response()]),
        apply_patch_scratch=lambda d: "ok",
        run_proof_scratch=lambda cmd: (1, "still failing"),
        budget=RefineBudget(max_turns=2),
    )
    assert result.passed is False
    assert result.turns == 2
    # a parseable candidate is still carried forward for the independent gate
    assert result.brain is not None
    assert "budget exhausted" in result.reason


def test_refine_feeds_back_a_rail_refusal_and_yields_no_candidate():
    bad = SAFE_DIFF.replace("agent/foo.py", "tools/approval.py")
    prompts = []
    result = refine(
        _req(),
        brain=_scripted_brain([_response(diff=bad, touches="tools/approval.py")], prompts),
        apply_patch_scratch=lambda d: (_ for _ in ()).throw(AssertionError("must not apply")),
        run_proof_scratch=lambda cmd: (0, ""),
        budget=RefineBudget(max_turns=2),
    )
    assert result.passed is False
    assert result.refused is True
    assert result.brain is None  # nothing rail-clean was produced
    assert "safety screen" in prompts[-1]  # the refusal was fed back


# --- the independent verdict still runs last ---------------------------------


def test_attempt_with_refinement_verifies_a_clean_fix():
    applied_live = []
    result, outcome = attempt_with_refinement(
        _req(),
        brain=_scripted_brain([_response(proof="pytest -q")]),
        apply_patch=lambda d: applied_live.append(d) or "live",
        execute=lambda cmd: (0, "ok"),
        scratch_apply=lambda d: "scratch",
        scratch_proof=lambda cmd: (0, "ok"),
    )
    assert result.passed is True
    assert outcome.outcome == "verified"
    assert outcome.verified is True
    assert len(applied_live) == 1  # applied to the live tree exactly once
    assert outcome.proposer != outcome.verifier


def test_scratch_pass_does_not_override_an_independent_refutation():
    # Scratch says pass, but the independent verifier's replay fails: the real
    # verdict must win. The scratch proof is a self-check, never the oracle.
    result, outcome = attempt_with_refinement(
        _req(),
        brain=_scripted_brain([_response(proof="pytest -q")]),
        apply_patch=lambda d: "live",
        execute=lambda cmd: (1, "fails for real"),
        scratch_apply=lambda d: "scratch",
        scratch_proof=lambda cmd: (0, "passed in scratch"),
    )
    assert result.passed is True
    assert outcome.outcome == "refuted"
    assert outcome.verified is False


def test_attempt_with_refinement_refuses_a_rail_proposal_without_touching_live():
    applied_live = []
    bad = SAFE_DIFF.replace("agent/foo.py", "agent/consensus/proofs.py")
    result, outcome = attempt_with_refinement(
        _req(),
        brain=_scripted_brain([_response(diff=bad, touches="agent/consensus/proofs.py")]),
        apply_patch=lambda d: applied_live.append(d) or "live",
        execute=lambda cmd: (0, "ok"),
        scratch_apply=lambda d: "scratch",
        scratch_proof=lambda cmd: (0, "ok"),
        budget=RefineBudget(max_turns=1),
    )
    assert result.brain is None
    assert outcome.outcome == "refused"
    assert applied_live == []  # the live tree was never touched
