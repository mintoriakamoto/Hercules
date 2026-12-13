"""Artex RSI guardrails (item 4): budget, rollback, held-out benchmarks.

These pin that each guardrail only ever tightens the loop: an over-budget change
is refused before it is applied; a change that does not verify is rolled back so
it never lingers in the tree; and a held-out benchmark failure downgrades an
otherwise-verified verdict to refuted. The independent gate is still the oracle —
these add bars, they do not move it.
"""

from __future__ import annotations

from agent.consensus.identity import Identity
from agent.consensus.proofs import Proof, make_runner
from agent.self_improve import (
    BenchmarkGate,
    EditBudget,
    ProposalRequest,
    diff_stats,
    edit_budget_reason,
    propose,
    restore_snapshot,
    run_guarded_improvement,
    run_held_out,
    snapshot_paths,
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


def _brain(resp):
    return lambda request: resp


def _req():
    return ProposalRequest(problem="remove a dead import in foo")


# --- edit budget -------------------------------------------------------------


def test_diff_stats_counts_content_not_headers():
    s = diff_stats(SAFE_DIFF)
    assert s["files"] == 1
    assert s["removed"] == 1  # the -import httpx line
    assert s["added"] == 0


def test_edit_budget_flags_too_many_files():
    two = SAFE_DIFF + (
        "diff --git a/agent/bar.py b/agent/bar.py\n"
        "--- a/agent/bar.py\n+++ b/agent/bar.py\n@@ -1 +1 @@\n-a\n+b\n"
    )
    assert edit_budget_reason(two, EditBudget(max_files=1)) is not None
    assert edit_budget_reason(two, EditBudget(max_files=2)) is None


def test_edit_budget_flags_too_many_lines_and_run_total():
    assert edit_budget_reason(SAFE_DIFF, EditBudget(max_lines=0)) is not None
    # per-change fits, but the running total pushes it over
    assert edit_budget_reason(
        SAFE_DIFF, EditBudget(max_lines=100, max_total_lines=1), spent_lines=1
    ) is not None


# --- one-step rollback -------------------------------------------------------


def test_snapshot_and_restore_round_trip(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("original")
    snap = snapshot_paths(["x.txt"], root=str(tmp_path))
    f.write_text("changed")
    restore_snapshot(snap, root=str(tmp_path))
    assert f.read_text() == "original"


def test_restore_removes_a_file_the_change_created(tmp_path):
    snap = snapshot_paths(["new.txt"], root=str(tmp_path))  # does not exist yet
    (tmp_path / "new.txt").write_text("created by the change")
    restore_snapshot(snap, root=str(tmp_path))
    assert not (tmp_path / "new.txt").exists()


# --- held-out benchmarks -----------------------------------------------------


def test_run_held_out_reports_the_first_failure():
    checks = [Proof(command="a", expect_exit=0), Proof(command="b", expect_exit=0)]
    execute = lambda cmd: (0, "") if cmd == "a" else (1, "nope")
    reason = run_held_out(execute, checks)
    assert reason is not None and "`b`" in reason
    assert run_held_out(lambda cmd: (0, ""), checks) is None


def test_benchmark_gate_downgrades_verified_when_a_held_out_check_fails():
    prop = propose(_req(), brain=_brain(_response(proof="pytest -q")), apply_patch=lambda d: "ok")
    # main proof passes, but the held-out lint check fails
    def execute(cmd):
        return (0, "ok") if cmd == "pytest -q" else (1, "lint failed")
    gate = BenchmarkGate.from_execute(
        execute, Identity.generate(), held_out=[Proof(command="ruff check", expect_exit=0)]
    )
    from agent.self_improve import run_improvement
    outcome = run_improvement(prop.improvement, proposer=Identity.generate(), gate=gate, implement=prop.implement)
    assert outcome.outcome == "refuted"  # held-out failure downgraded the verdict


def test_benchmark_gate_verifies_when_all_held_out_pass():
    prop = propose(_req(), brain=_brain(_response(proof="pytest -q")), apply_patch=lambda d: "ok")
    gate = BenchmarkGate.from_execute(
        lambda cmd: (0, "ok"), Identity.generate(),
        held_out=[Proof(command="ruff check", expect_exit=0)],
    )
    from agent.self_improve import run_improvement
    outcome = run_improvement(prop.improvement, proposer=Identity.generate(), gate=gate, implement=prop.implement)
    assert outcome.outcome == "verified"


# --- the guarded attempt, composed -------------------------------------------


def test_guarded_attempt_refuses_over_budget_before_applying():
    applied = []
    prop = propose(_req(), brain=_brain(_response()), apply_patch=lambda d: applied.append(d) or "ok")
    gate = BenchmarkGate.from_execute(lambda cmd: (0, "ok"), Identity.generate())
    outcome = run_guarded_improvement(
        prop, gate=gate, proposer=Identity.generate(), budget=EditBudget(max_files=0)
    )
    assert outcome.outcome == "refused"
    assert "edit budget" in outcome.reason
    assert applied == []  # nothing applied when over budget


def test_guarded_attempt_rolls_back_a_failing_change(tmp_path):
    target = tmp_path / "agent" / "foo.py"
    target.parent.mkdir(parents=True)
    target.write_text("import httpx\nimport os\n")

    def apply_patch(diff):
        target.write_text("import os\n")  # the change
        return "applied"

    prop = propose(_req(), brain=_brain(_response(proof="pytest -q")), apply_patch=apply_patch)
    # independent proof fails -> the change must be rolled back
    gate = BenchmarkGate.from_execute(lambda cmd: (1, "boom"), Identity.generate())
    outcome = run_guarded_improvement(
        prop, gate=gate, proposer=Identity.generate(), root=str(tmp_path)
    )
    assert outcome.outcome == "refuted"
    assert target.read_text() == "import httpx\nimport os\n"  # restored


def test_guarded_attempt_keeps_a_verified_change(tmp_path):
    target = tmp_path / "agent" / "foo.py"
    target.parent.mkdir(parents=True)
    target.write_text("import httpx\nimport os\n")

    def apply_patch(diff):
        target.write_text("import os\n")
        return "applied"

    prop = propose(_req(), brain=_brain(_response(proof="pytest -q")), apply_patch=apply_patch)
    gate = BenchmarkGate.from_execute(lambda cmd: (0, "ok"), Identity.generate())
    outcome = run_guarded_improvement(
        prop, gate=gate, proposer=Identity.generate(), root=str(tmp_path)
    )
    assert outcome.outcome == "verified"
    assert target.read_text() == "import os\n"  # a verified change survives
