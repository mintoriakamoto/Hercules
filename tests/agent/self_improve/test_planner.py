"""The outer planner (item 3): a backlog driven over the fitness ledger.

These pin the sequencing contract: targets run highest-priority first, a
verified outcome retires its target, a target that keeps failing is abandoned at
the attempt cap (so the loop never thrashes), a problem the ledger already
records as verified is never re-proposed, and the backlog survives a reload. The
planner drives an *injected* attempt, so every rail still lives in the attempt,
not here.
"""

from __future__ import annotations

from agent.self_improve import (
    ABANDONED,
    DONE,
    PENDING,
    FitnessLedger,
    Planner,
)
from agent.self_improve.targets import REFUTED, VERIFIED, AttemptOutcome


def _outcome(problem, outcome):
    return AttemptOutcome(
        problem=problem,
        outcome=outcome,
        verified=(outcome == VERIFIED),
        reason="",
        proposer="p",
        verifier="v",
        ts=1,
        touches=(),
    )


def _planner(tmp_path, **kw):
    ledger = FitnessLedger(tmp_path / "fitness.jsonl")
    return Planner(tmp_path / "backlog.json", ledger, **kw), ledger


def test_enqueue_is_idempotent_on_the_same_problem(tmp_path):
    planner, _ = _planner(tmp_path)
    a = planner.enqueue("fix the flaky import")
    b = planner.enqueue("fix the flaky import")
    assert a.id == b.id
    assert len(planner.targets()) == 1


def test_runs_highest_priority_first(tmp_path):
    planner, _ = _planner(tmp_path)
    planner.enqueue("low", priority=1)
    planner.enqueue("high", priority=9)
    seen = []

    def attempt(req):
        seen.append(req.problem)
        return _outcome(req.problem, VERIFIED)

    planner.run(attempt)
    assert seen[0] == "high"
    assert seen[1] == "low"


def test_verified_target_is_marked_done(tmp_path):
    planner, _ = _planner(tmp_path)
    planner.enqueue("fixable")
    planner.run_next(lambda req: _outcome(req.problem, VERIFIED))
    assert planner.targets()[0].status == DONE


def test_failing_target_is_abandoned_at_the_cap(tmp_path):
    planner, _ = _planner(tmp_path, max_attempts=2)
    planner.enqueue("never passes")
    tries = []

    def attempt(req):
        tries.append(req.problem)
        return _outcome(req.problem, REFUTED)

    planner.run(attempt, max_cycles=10)
    assert len(tries) == 2  # capped, not looping forever
    assert planner.targets()[0].status == ABANDONED


def test_problem_already_verified_in_the_ledger_is_not_reproposed(tmp_path):
    planner, ledger = _planner(tmp_path)
    ledger.record(_outcome("already done", VERIFIED))
    planner.enqueue("already done")
    called = []
    planner.run(lambda req: called.append(req.problem) or _outcome(req.problem, VERIFIED))
    assert called == []  # never attempted
    assert planner.targets()[0].status == DONE


def test_backlog_persists_across_reload(tmp_path):
    planner, ledger = _planner(tmp_path)
    planner.enqueue("persist me", priority=3)
    planner.run_next(lambda req: _outcome(req.problem, REFUTED))  # attempts -> 1

    reopened = Planner(tmp_path / "backlog.json", ledger)
    t = reopened.targets()[0]
    assert t.problem == "persist me"
    assert t.priority == 3
    assert t.attempts == 1
    assert t.status == PENDING


def test_run_stops_when_backlog_is_spent(tmp_path):
    planner, _ = _planner(tmp_path)
    planner.enqueue("one")
    planner.enqueue("two")
    results = planner.run(lambda req: _outcome(req.problem, VERIFIED), max_cycles=50)
    assert len(results) == 2
    assert planner.summary()[DONE] == 2
    # a second run has nothing left to do
    assert planner.run(lambda req: _outcome(req.problem, VERIFIED)) == []


def test_planner_only_sequences_outcomes_it_is_given(tmp_path):
    # The planner records no verdict of its own: its view of a target comes
    # straight from the injected attempt's outcome.
    planner, _ = _planner(tmp_path)
    planner.enqueue("decided elsewhere")
    out = planner.run_next(lambda req: _outcome(req.problem, REFUTED))
    assert out.outcome == REFUTED
    assert planner.targets()[0].last_outcome == REFUTED
