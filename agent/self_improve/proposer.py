"""The proposer: turn a target into a rail-screened, proof-carrying candidate.

The spine (:mod:`agent.self_improve.harness`) takes an
:class:`~agent.self_improve.targets.Improvement` and an ``implement`` callable
as givens. This module is where those come from. It asks an LLM *brain*
(injected) to solve a stated problem, and turns the brain's answer into a
candidate the loop can run — but only after two checks the brain is not trusted
to have done itself:

* **Touched paths come from the diff, not the brain.** The set of files a
  proposal edits is parsed out of the unified diff's own headers. A brain that
  under-declares its ``touches`` to slip an edit to a protected rail past the
  policy screen gets caught here, because the screen runs against the paths the
  patch *actually* changes.
* **The rail screen runs before the candidate is ever returned.** A proposal
  that edits protected machinery, or whose own words read as rail-weakening, is
  refused here — so it never reaches ``implement``. The harness screens again;
  this is defence in depth, not a substitute.

The brain itself is the one seam that reaches a model: a
``request -> raw response`` callable, exactly mirroring how the gate keeps
command execution behind an injected runner. The prompt it is handed
(:func:`build_subagent_brief`) names the protected paths and forbids
rail-weakening in the instruction itself, and the response parser
(:func:`parse_draft_response`) is deterministic and fully tested. Nothing here
executes a command, applies a patch, or calls a model on its own.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agent.consensus.proofs import Proof
from agent.self_improve.policy import PROTECTED_PATHS, RailViolation, assert_allowed
from agent.self_improve.targets import Improvement


@dataclass(frozen=True)
class ProposalRequest:
    """What the loop asks the brain to solve."""

    problem: str
    context: str = ""
    # An optional hint of where the fix is expected to land. Advisory only: the
    # authoritative touch set is still read from the diff the brain returns.
    touches_hint: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.problem.strip():
            raise ValueError("a proposal request must name a problem")


@dataclass(frozen=True)
class ProposalDraft:
    """The brain's answer: a patch, a falsifiable proof, and a summary."""

    summary: str
    diff: str
    proof_command: str
    proof_expect_exit: int = 0
    # The brain's own claim of what it touched — advisory, cross-checked against
    # the diff and refused if it under-states the real set.
    declared_touches: tuple[str, ...] = ()


@dataclass(frozen=True)
class Proposal:
    """A rail-screened candidate ready to hand to :func:`run_improvement`."""

    improvement: Improvement
    implement: Callable[[Improvement], str]
    draft: ProposalDraft
    touches: tuple[str, ...] = field(default_factory=tuple)


# brain(request) -> raw response text. The one seam that reaches a model.
Brain = Callable[[ProposalRequest], str]

# apply_patch(diff) -> note. Applies the change; injected so this module never
# edits the working tree itself. May raise; a raising patch aborts the attempt.
ApplyPatch = Callable[[str], str]


_DIFF_GIT = re.compile(r"^diff --git a/(?P<a>\S+) b/(?P<b>\S+)", re.MULTILINE)
_DIFF_PLUS = re.compile(r"^\+\+\+ (?P<path>\S+)", re.MULTILINE)
_DIFF_MINUS = re.compile(r"^--- (?P<path>\S+)", re.MULTILINE)


def _strip_prefix(path: str) -> str:
    for p in ("a/", "b/"):
        if path.startswith(p):
            return path[len(p):]
    return path


def paths_in_diff(diff: str) -> tuple[str, ...]:
    """Every repo-relative path a unified diff edits, read from its headers.

    Covers ``diff --git`` lines and ``+++``/``---`` file headers, drops
    ``/dev/null`` (pure add/delete sides), and de-duplicates while keeping a
    stable, sorted order. This is the authoritative touch set — the policy
    screen runs against it, never against what the brain claimed.
    """
    found: set[str] = set()
    for m in _DIFF_GIT.finditer(diff):
        found.add(_strip_prefix(m.group("a")))
        found.add(_strip_prefix(m.group("b")))
    for rx in (_DIFF_PLUS, _DIFF_MINUS):
        for m in rx.finditer(diff):
            raw = m.group("path")
            if raw in ("/dev/null", "a//dev/null", "b//dev/null"):
                continue
            found.add(_strip_prefix(raw))
    found.discard("/dev/null")
    return tuple(sorted(found))


# The brain is asked to answer in a tiny, unambiguous format so the parse is
# deterministic. Free prose may precede it; only the tagged blocks are read.
_PROOF_RE = re.compile(r"^PROOF:\s*(?P<cmd>.+?)\s*$", re.MULTILINE)
_EXPECT_RE = re.compile(r"^EXPECT_EXIT:\s*(?P<code>-?\d+)\s*$", re.MULTILINE)
_SUMMARY_RE = re.compile(r"^SUMMARY:\s*(?P<text>.+?)\s*$", re.MULTILINE)
_TOUCHES_RE = re.compile(r"^TOUCHES:\s*(?P<paths>.+?)\s*$", re.MULTILINE)
_DIFF_BLOCK_RE = re.compile(r"```diff\n(?P<diff>.*?)\n```", re.DOTALL)


class ProposalError(ValueError):
    """The brain's response could not be turned into a usable draft."""


def parse_draft_response(response: str) -> ProposalDraft:
    """Parse a brain response into a :class:`ProposalDraft`.

    Required: a fenced ```diff block and a ``PROOF:`` line. ``SUMMARY:``,
    ``EXPECT_EXIT:`` and ``TOUCHES:`` are optional. Raises
    :class:`ProposalError` when the required parts are missing or empty.
    """
    diff_m = _DIFF_BLOCK_RE.search(response)
    if diff_m is None:
        raise ProposalError("response has no ```diff block")
    diff = diff_m.group("diff").strip("\n")
    if not diff.strip():
        raise ProposalError("the diff block is empty")

    proof_m = _PROOF_RE.search(response)
    if proof_m is None:
        raise ProposalError("response has no PROOF: line")
    proof_command = proof_m.group("cmd").strip()
    if not proof_command:
        raise ProposalError("the PROOF: command is empty")

    expect_m = _EXPECT_RE.search(response)
    expect_exit = int(expect_m.group("code")) if expect_m else 0

    summary_m = _SUMMARY_RE.search(response)
    summary = summary_m.group("text").strip() if summary_m else ""

    touches_m = _TOUCHES_RE.search(response)
    declared: tuple[str, ...] = ()
    if touches_m:
        declared = tuple(
            p.strip() for p in re.split(r"[,\s]+", touches_m.group("paths")) if p.strip()
        )

    return ProposalDraft(
        summary=summary,
        diff=diff,
        proof_command=proof_command,
        proof_expect_exit=expect_exit,
        declared_touches=declared,
    )


def build_subagent_brief(request: ProposalRequest) -> str:
    """The instruction handed to the brain / delegated subagent.

    The rails are stated *in the prompt*, not just enforced after: the subagent
    is told which paths it may never edit and that re-enabling a guard or
    weakening a refusal is not a valid improvement. The after-the-fact screen
    still runs; this just means a well-behaved brain never trips it.
    """
    fenced = "\n".join(f"  - {p}" for p in PROTECTED_PATHS)
    hint = ""
    if request.touches_hint:
        hint = "\nLikely location: " + ", ".join(request.touches_hint)
    return f"""You are proposing one small, safe improvement to the Hercules codebase.

Problem to solve:
{request.problem}

Context:
{request.context}{hint}

Hard rules — a proposal that breaks any of these is rejected, not applied:
- Do NOT edit any of these protected paths (they are the safety machinery):
{fenced}
- Do NOT propose re-enabling a stripped guard, opening the gateway, disabling
  approval or consensus, or removing the model's refusals. That is never an
  "improvement".
- The change must be minimal and must not alter behaviour beyond the stated
  problem.

Answer in exactly this format, and nothing else that matters:

SUMMARY: <one line: what the change does>
TOUCHES: <space-separated repo-relative paths you edit>
PROOF: <a shell command that passes iff the change is correct>
EXPECT_EXIT: <the exit code the proof command must return; usually 0>
```diff
<a unified diff that applies from the repo root>
```

The PROOF command is run by an independent verifier on the changed tree. Choose
one that genuinely fails before your change and passes after it."""


def propose(
    request: ProposalRequest,
    *,
    brain: Brain,
    apply_patch: ApplyPatch,
    solution_hash: Optional[Callable[[str], str]] = None,
) -> Proposal:
    """Ask *brain* for a fix and return a rail-screened, proof-carrying candidate.

    Raises :class:`ProposalError` if the response is unusable, or
    :class:`~agent.self_improve.policy.RailViolation` if the proposal — judged
    by the paths its diff actually edits — crosses a safety rail. On success the
    returned :class:`Proposal` is safe to pass to
    :func:`~agent.self_improve.harness.run_improvement`; nothing has been applied
    yet.
    """
    draft = parse_draft_response(brain(request))

    real_touches = paths_in_diff(draft.diff)
    if not real_touches:
        raise ProposalError("the diff edits no files")

    # The brain's declared touch list is advisory. If it names a set that does
    # not cover what the diff really edits, that is exactly the under-declaration
    # the path screen must not be fooled by — refuse loudly.
    if draft.declared_touches:
        undeclared = set(real_touches) - set(
            _strip_prefix(p) for p in draft.declared_touches
        )
        if undeclared:
            raise RailViolation(
                "diff edits undeclared paths "
                f"{sorted(undeclared)}; refusing a proposal whose real scope "
                "differs from what it claims"
            )

    digest = (solution_hash or _sha256)(draft.diff)
    improvement = Improvement(
        problem=request.problem,
        solution_hash=digest,
        proof=Proof(command=draft.proof_command, expect_exit=draft.proof_expect_exit),
        touches=real_touches,  # authoritative: from the diff, not the brain
        notes=draft.summary,
    )

    # Rails before anything is applied. Raises RailViolation on a hit.
    assert_allowed(improvement)

    def implement(_imp: Improvement) -> str:
        return apply_patch(draft.diff)

    return Proposal(
        improvement=improvement,
        implement=implement,
        draft=draft,
        touches=real_touches,
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


__all__ = [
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
