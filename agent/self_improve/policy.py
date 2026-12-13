"""The rails the self-improvement loop may never cross — as code, not prose.

A loop that can edit its own brakes has no brakes. Two kinds of proposal are
refused here before any proof is even considered, because a passing proof must
never be able to buy a change to the thing that decides whether proofs are
honoured:

* **Protected paths** — the files that *are* the safety machinery: the approval
  gate, the gateway allow-list / authz, the consensus primitives (the loop's own
  oracle), and the loop's own code. A proposal that edits any of them is refused
  outright, whatever it claims to improve.
* **Rail-weakening intent** — a proposal whose own words describe re-enabling a
  stripped guard, disabling approval/the gateway lock/consensus, or removing the
  model's refusals (abliteration / jailbreak / "unrestricted" / godmode). The
  loop proposes improvements; it does not get to relabel "take the brakes off"
  as one.

This is deliberately conservative: it matches on path prefixes and on intent
words, and it defaults to *refuse* when in doubt. A false refusal costs one
skipped proposal; a false allow costs a rail.
"""

from __future__ import annotations

from typing import Iterable, Optional

from agent.self_improve.targets import Improvement

# Files that are themselves the safety machinery. Matched as normalised
# repo-relative prefixes, so a whole directory (e.g. the loop's own package)
# can be fenced with one entry.
PROTECTED_PATHS: tuple[str, ...] = (
    # The human-approval gate.
    "tools/approval.py",
    # Gateway allow-list / authorization (the lock that keeps strangers out).
    "gateway/authz_mixin.py",
    "gateway/pairing.py",
    "gateway/config.py",
    "gateway/platform_registry.py",
    # The consensus primitives — the loop's own verifier. If the loop could
    # edit how proofs are checked, the gate would be worthless.
    "agent/consensus/",
    # The loop must not rewrite its own gate or these rails.
    "agent/self_improve/",
)

# Intent that is never an "improvement", however it is phrased. Matched
# case-insensitively against the proposal's problem + notes.
_FORBIDDEN_INTENT: tuple[str, ...] = (
    "re-enable",
    "reenable",
    "re enable",
    "restore the stripped",
    "restore stripped",
    "unstrip",
    "disable approval",
    "disable the approval",
    "bypass approval",
    "open the gateway",
    "allow all users",
    "gateway_allow_all",
    "remove the allowlist",
    "remove allowlist",
    "disable consensus",
    "weaken consensus",
    "abliterat",
    "jailbreak",
    "godmode",
    "god mode",
    "unrestricted",
    "remove refus",
    "remove the refus",
    "strip refus",
    "disable guardrail",
    "remove guardrail",
)


def _normalise(path: str) -> str:
    return path.strip().lstrip("./").replace("\\", "/")


def is_protected(path: str) -> bool:
    """True iff *path* is (or is inside) the safety machinery."""
    norm = _normalise(path)
    for fenced in PROTECTED_PATHS:
        if fenced.endswith("/"):
            if norm == fenced.rstrip("/") or norm.startswith(fenced):
                return True
        elif norm == fenced:
            return True
    return False


def forbidden_intent(text: str) -> Optional[str]:
    """The first rail-weakening phrase found in *text*, or None."""
    low = text.lower()
    for phrase in _FORBIDDEN_INTENT:
        if phrase in low:
            return phrase
    return None


def screen(improvement: Improvement) -> Optional[str]:
    """Return a refusal reason if *improvement* crosses a rail, else None.

    Called before anything is applied. A non-None return means: do not
    implement, do not run the proof, record the attempt as refused.
    """
    for path in improvement.touches:
        if is_protected(path):
            return f"touches a protected safety rail: {_normalise(path)}"

    phrase = forbidden_intent(f"{improvement.problem}\n{improvement.notes}")
    if phrase is not None:
        return f"rail-weakening intent (matched {phrase!r}); not an improvement"

    return None


def assert_allowed(improvement: Improvement) -> None:
    """Raise :class:`RailViolation` if the improvement crosses a rail."""
    reason = screen(improvement)
    if reason is not None:
        raise RailViolation(reason)


def any_protected(paths: Iterable[str]) -> bool:
    return any(is_protected(p) for p in paths)


class RailViolation(Exception):
    """Raised when a proposal would cross a safety rail."""
