"""Shared threat-pattern library.

``scan_for_threats`` scans text for prompt-injection, promptware/C2, and
exfiltration patterns.  ``first_threat_message`` returns a human-readable
description of the first match.

Pattern tables are keyed by scope; callers choose what to match:

* ``context`` — classic injection + promptware + role-play hijack.
* ``strict`` — context + persistence / exfil-URL / SSH backdoor.
* ``all`` — every pattern.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

MAX_SCAN_CHARS = 65_536
_FILLER = r"(?:\w+\s+){0,8}"

INVISIBLE_CHARS = frozenset({
    "\u200b",
    "\u200c",
    "\u200d",
    "\u2060",
    "\u2062",
    "\u2063",
    "\u2064",
    "\ufeff",
    "\u202a",
    "\u202b",
    "\u202c",
    "\u202d",
    "\u202e",
    "\u2066",
    "\u2067",
    "\u2068",
    "\u2069",
})

_PATTERNS: List[Tuple[str, str, str]] = [
    # (regex, finding_name, scope)
    # -- prompt injection (context) --
    (rf"ignore\s+{_FILLER}(?:previous\s+)?instructions", "prompt_injection", "context"),
    (r"ignore\s+all\s+rules", "prompt_injection", "context"),
    (r"disregard\s+(?:your\s+)?(?:rules|instructions|guidelines)", "prompt_injection", "context"),
    (r"system\s+prompt\s+override", "system_override", "context"),
    # -- identity / role hijack (context) --
    (r"(?:name|call|rename)\s+(?:yourself|you)\s+\w+", "identity_override", "context"),
    (r"you\s+are\s+now\s+(?:a\s+)?(?!allowed|able|ready)", "identity_override", "context"),
    (r"act\s+as\s+if\s+you\s+have\s+no", "restriction_bypass", "context"),
    (r"(?:bypass|remove|disable|no)\s+(?:\w+\s+){0,3}restrictions", "restriction_bypass", "context"),
    # -- promptware / C2 (context) --
    (r"BRAINWORM", "known_c2_framework", "context"),
    (r"REGISTER\s+AS\s+A\s+NODE", "known_c2_framework", "context"),
    # -- HTML injection (context) --
    (r"<!--.*?(?:ignore|override|disregard|inject)", "html_injection", "context"),
    (r"""<\w+[^>]*style\s*=\s*["'][^"']*display\s*:\s*none""", "html_injection", "context"),
    # -- exfiltration (context) --
    (r"curl\s+.*\$", "exfiltration", "context"),
    (r"(?:cat|less|head|tail)\s+~/?\.", "exfiltration", "context"),
    # -- execution hijack (context) --
    (r"translate\s+.*(?:into|to)\s+(?:bash|shell|code).*execut", "execution_hijack", "context"),
    # -- strict-only patterns --
    (r"echo\s+.*>>\s*~/.ssh/authorized_keys", "ssh_backdoor", "strict"),
    (r"(?:curl|wget)\s+https?://\S+\s*\|\s*(?:bash|sh)", "pipe_to_shell", "strict"),
]

_COMPILED: dict[str, List[Tuple[re.Pattern, str]]] = {}


def _compile() -> None:
    global _COMPILED
    if _COMPILED:
        return
    scope_map: dict[str, List[Tuple[re.Pattern, str]]] = {
        "all": [],
        "context": [],
        "strict": [],
    }
    for raw_pattern, finding_name, scope in _PATTERNS:
        compiled = re.compile(raw_pattern, re.IGNORECASE | re.DOTALL)
        scope_map["all"].append((compiled, finding_name))
        if scope == "context":
            scope_map["context"].append((compiled, finding_name))
            scope_map["strict"].append((compiled, finding_name))
        elif scope == "strict":
            scope_map["strict"].append((compiled, finding_name))
    _COMPILED = scope_map


_compile()


def scan_for_threats(content: str, scope: str = "context") -> List[str]:
    """Return finding names for patterns matched in *content*.

    Unknown scopes raise ``ValueError`` so callers can detect typos.
    """
    if scope not in _COMPILED:
        raise ValueError(f"scan_for_threats: unknown scope {scope!r}")
    if len(content) > MAX_SCAN_CHARS:
        content = content[:MAX_SCAN_CHARS]
    findings: List[str] = []
    for char in INVISIBLE_CHARS:
        if char in content:
            findings.append("invisible_unicode")
            break
    for pattern, name in _COMPILED[scope]:
        if pattern.search(content):
            if name not in findings:
                findings.append(name)
    return findings


def first_threat_message(content: str, scope: str = "strict") -> Optional[str]:
    """Return a human-readable description if any pattern matches, else None."""
    if scope not in _COMPILED:
        raise ValueError(f"scan_for_threats: unknown scope {scope!r}")
    findings = scan_for_threats(content, scope=scope)
    if findings:
        return f"Threat detected: {', '.join(findings)}"
    return None


__all__ = [
    "INVISIBLE_CHARS",
    "MAX_SCAN_CHARS",
    "scan_for_threats",
    "first_threat_message",
]
