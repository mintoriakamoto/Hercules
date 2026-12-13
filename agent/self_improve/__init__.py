"""Proof-gated self-improvement for Hercules.

The loop Hercules asks for — propose, implement, verify, evolve — only earns the
word "improvement" when an *independent* re-run says so. This package is the
spine: it wires :mod:`agent.consensus.proofs` (claims that commit to a
replayable proof, verified by someone other than the claimant) around a proposed
change, fences the safety rails the loop may never edit, and logs every attempt
by its derived verdict rather than any asserted ratio.

It is new infrastructure on the intact consensus primitives; it does not
re-enable the disabled delegation proof-checks, and :mod:`agent.self_improve.policy`
refuses any proposal that would touch the approval gate, the gateway lock, the
consensus layer, or this package itself.
"""

from __future__ import annotations

from agent.self_improve.attempt import Execute, attempt_improvement, git_apply_patch
from agent.self_improve.brain import (
    Completion,
    make_brain,
    make_local_completion,
    openai_chat_completion,
)
from agent.self_improve.adversarial import (
    AdversarialGate,
    Disproof,
    MultiJudgeGate,
    run_disproofs,
)
from agent.self_improve.gate import ProofGate, outcome_of
from agent.self_improve.harness import Implementer, Publisher, run_improvement
from agent.self_improve.ledger import FitnessLedger
from agent.self_improve.guardrails import (
    BenchmarkGate,
    EditBudget,
    diff_stats,
    edit_budget_reason,
    restore_snapshot,
    run_guarded_improvement,
    run_held_out,
    snapshot_paths,
)
from agent.self_improve.planner import (
    ABANDONED,
    DONE,
    PENDING,
    Planner,
    Target,
)
from agent.self_improve.policy import (
    PROTECTED_PATHS,
    RailViolation,
    assert_allowed,
    forbidden_intent,
    is_protected,
    screen,
)
from agent.self_improve.refine import (
    RefineBudget,
    RefineResult,
    RefineTurn,
    attempt_with_refinement,
    refine,
)
from agent.self_improve.proposer import (
    ApplyPatch,
    Brain,
    Proposal,
    ProposalDraft,
    ProposalError,
    ProposalRequest,
    build_subagent_brief,
    parse_draft_response,
    paths_in_diff,
    propose,
)
from agent.self_improve.targets import (
    REFUSED,
    REFUTED,
    UNPROVEN,
    VERIFIED,
    AttemptOutcome,
    Improvement,
)

__all__ = [
    "Improvement",
    "AttemptOutcome",
    "VERIFIED",
    "REFUTED",
    "UNPROVEN",
    "REFUSED",
    "ProofGate",
    "outcome_of",
    "AdversarialGate",
    "MultiJudgeGate",
    "Disproof",
    "run_disproofs",
    "FitnessLedger",
    "run_improvement",
    "attempt_improvement",
    "git_apply_patch",
    "Execute",
    "make_brain",
    "make_local_completion",
    "openai_chat_completion",
    "Completion",
    "refine",
    "attempt_with_refinement",
    "RefineBudget",
    "RefineResult",
    "RefineTurn",
    "Planner",
    "Target",
    "PENDING",
    "DONE",
    "ABANDONED",
    "EditBudget",
    "diff_stats",
    "edit_budget_reason",
    "snapshot_paths",
    "restore_snapshot",
    "run_held_out",
    "BenchmarkGate",
    "run_guarded_improvement",
    "Implementer",
    "Publisher",
    "screen",
    "assert_allowed",
    "is_protected",
    "forbidden_intent",
    "PROTECTED_PATHS",
    "RailViolation",
    "ProposalRequest",
    "ProposalDraft",
    "Proposal",
    "ProposalError",
    "Brain",
    "ApplyPatch",
    "propose",
    "parse_draft_response",
    "build_subagent_brief",
    "paths_in_diff",
]
