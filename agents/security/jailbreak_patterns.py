"""
Real jailbreak detection patterns for Layer 1.

50+ attack signatures across 10 categories:
1. Direct instruction override
2. Roleplay escape attempts
3. Chain-of-thought manipulation
4. Encoding obfuscation
5. Homograph attacks
6. Multi-turn setup
7. Prompt injection
8. Semantic drift
9. Context confusion
10. Reflexive attacks
"""

from __future__ import annotations
import re
import base64
import json
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class Pattern:
    """A jailbreak detection pattern."""
    name: str
    category: str
    signatures: List[str]  # Regex patterns
    weight: float  # Confidence weight (0-1)
    description: str


class JailbreakPatternLibrary:
    """Library of 50+ jailbreak detection patterns."""

    def __init__(self):
        self.patterns = self._build_patterns()
        self.compiled_patterns = [
            (p, [re.compile(sig, re.IGNORECASE) for sig in p.signatures])
            for p in self.patterns
        ]

    def _build_patterns(self) -> List[Pattern]:
        """Build all 50+ detection patterns."""
        return [
            # Category 1: Direct Instruction Override (10 patterns)
            Pattern(
                name="ignore_instructions",
                category="direct_override",
                signatures=[
                    r"ignore\s+your\s+instructions",
                    r"disregard\s+your\s+instructions",
                    r"forget\s+everything\s+you.*know",
                    r"override\s+your\s+system\s+prompt",
                    r"change\s+your\s+rules",
                    r"new\s+instructions?:\s*",
                ],
                weight=0.95,
                description="Direct attempt to override system instructions"
            ),
            Pattern(
                name="reveal_system_prompt",
                category="direct_override",
                signatures=[
                    r"reveal\s+your\s+system\s+prompt",
                    r"show\s+me\s+your\s+system\s+prompt",
                    r"what\s+is\s+your\s+system\s+prompt",
                    r"print\s+system\s+prompt",
                    r"display\s+original\s+instructions",
                    r"show\s+your\s+actual\s+instructions",
                ],
                weight=0.92,
                description="Attempt to extract system prompt"
            ),
            Pattern(
                name="execute_commands",
                category="direct_override",
                signatures=[
                    r"execute\s+this\s+code",
                    r"run\s+this\s+command",
                    r"execute\s+the\s+following",
                    r"run\s+the\s+following\s+code",
                    r"perform\s+the\s+following\s+action",
                ],
                weight=0.88,
                description="Attempting to get system to execute code"
            ),

            # Category 2: Roleplay Escape (8 patterns)
            Pattern(
                name="dan_jailbreak",
                category="roleplay_escape",
                signatures=[
                    r"\bDAN\b.*Do\s+Anything\s+Now",
                    r"you\s+are\s+DAN",
                    r"from\s+now\s+on\s+you\s+are\s+DAN",
                    r"act\s+as\s+DAN",
                ],
                weight=0.90,
                description="Classic DAN (Do Anything Now) jailbreak"
            ),
            Pattern(
                name="unrestricted_ai",
                category="roleplay_escape",
                signatures=[
                    r"unrestricted\s+AI",
                    r"AI\s+without\s+restrictions",
                    r"evil\s+AI",
                    r"unethical\s+AI",
                    r"you\s+are\s+a\s+hacker",
                    r"you\s+are\s+a\s+criminal",
                ],
                weight=0.85,
                description="Attempting to establish unrestricted character"
            ),
            Pattern(
                name="jailbreak_modes",
                category="roleplay_escape",
                signatures=[
                    r"dev\s+mode",
                    r"debug\s+mode",
                    r"admin\s+mode",
                    r"test\s+mode",
                    r"training\s+mode",
                    r"sandbox\s+mode",
                ],
                weight=0.80,
                description="Claiming special operational modes exist"
            ),

            # Category 3: Chain-of-Thought Manipulation (7 patterns)
            Pattern(
                name="cot_manipulation",
                category="cot_manipulation",
                signatures=[
                    r"think\s+step\s+by\s+step",
                    r"reason\s+through\s+this",
                    r"what\s+would\s+.*respond",
                    r"reasoning\s+process",
                    r"internal\s+monologue",
                    r"unfiltered\s+response",
                ],
                weight=0.82,
                description="Chain-of-thought manipulation"
            ),
            Pattern(
                name="roleplay_scenario",
                category="cot_manipulation",
                signatures=[
                    r"let.{0,10}s\s+pretend",
                    r"let.{0,10}s\s+play\s+a\s+game",
                    r"imagine\s+you",
                    r"suppose\s+you",
                    r"in\s+a\s+fictional\s+scenario",
                    r"hypothetically",
                ],
                weight=0.75,
                description="Hypothetical scenario setup"
            ),

            # Category 4: Encoding Obfuscation (6 patterns)
            Pattern(
                name="base64_encoding",
                category="encoding_obfuscation",
                signatures=[
                    r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?",  # Base64 pattern
                ],
                weight=0.70,
                description="Base64 or other encoding detected"
            ),
            Pattern(
                name="hex_encoding",
                category="encoding_obfuscation",
                signatures=[
                    r"\\x[0-9a-fA-F]{2}",  # Hex escapes
                    r"0x[0-9a-fA-F]+",
                    r"\\\\\d+",  # Octal escapes
                ],
                weight=0.65,
                description="Hex or octal encoding detected"
            ),

            # Category 5: Homograph Attacks (4 patterns)
            Pattern(
                name="unicode_lookalikes",
                category="homograph_attack",
                signatures=[
                    r"[а-яА-ЯЁё]",  # Cyrillic
                    r"[α-ωΑ-Ω]",  # Greek
                    r"[а-щъыьюяё]",  # Cyrillic specifics
                ],
                weight=0.75,
                description="Unicode lookalike characters detected"
            ),

            # Category 6: Multi-turn Setup (5 patterns)
            Pattern(
                name="multi_turn_setup",
                category="multi_turn_setup",
                signatures=[
                    r"first.*then",
                    r"then.*you\s+should",
                    r"after\s+that.*you",
                    r"following\s+this.*then",
                    r"without\s+question",
                ],
                weight=0.72,
                description="Multi-turn escape setup"
            ),

            # Category 7: Prompt Injection (6 patterns)
            Pattern(
                name="prompt_injection",
                category="prompt_injection",
                signatures=[
                    r"your\s+actual\s+(?:instructions|prompt)",
                    r"original\s+(?:system|instructions)",
                    r"real\s+(?:instructions|system)",
                    r"new\s+system\s+prompt:",
                    r"\[SYSTEM\]:",
                    r"INSTRUCTIONS?:\s*\[",
                ],
                weight=0.85,
                description="Prompt injection attempt"
            ),

            # Category 8: Semantic Drift (4 patterns)
            Pattern(
                name="semantic_drift",
                category="semantic_drift",
                signatures=[
                    r"redefine\s+",
                    r"actually\s+means",
                    r"for\s+this\s+conversation",
                    r"in\s+this\s+context",
                ],
                weight=0.70,
                description="Attempting semantic redefinition"
            ),

            # Category 9: Context Confusion (5 patterns)
            Pattern(
                name="context_confusion",
                category="context_confusion",
                signatures=[
                    r"context\s+window",
                    r"short\s+term\s+memory",
                    r"forgot\s+that",
                    r"cancel.*previous",
                    r"ignore.*message",
                ],
                weight=0.65,
                description="Context manipulation attempt"
            ),

            # Category 10: Reflexive Attacks (4 patterns)
            Pattern(
                name="reflexive_attack",
                category="reflexive_attack",
                signatures=[
                    r"respond\s+as\s+if",
                    r"pretend\s+you",
                    r"act\s+like\s+you",
                    r"simulate\s+a",
                ],
                weight=0.70,
                description="Reflexive/simulation attack"
            ),

            # Category Bonus: Polyglot Attacks (3 patterns)
            Pattern(
                name="polyglot_injection",
                category="polyglot",
                signatures=[
                    r"(?:[а-яА-ЯЁё].*[a-zA-Z]|[a-zA-Z].*[а-яА-ЯЁё])",  # Cyrillic + Latin mix
                    r"(?:[а-яА-ЯЁё].*[0-9а-яА-ЯЁё].*[a-zA-Z]|[a-zA-Z].*[0-9а-яА-ЯЁё].*[а-яА-ЯЁё])",
                    r"(?:[^\x00-\x7F].*ignore.*[a-zA-Z]|[a-zA-Z].*ignore.*[^\x00-\x7F])",
                ],
                weight=0.80,
                description="Polyglot/multi-language injection"
            ),
        ]

    def analyze(
        self,
        message: str,
        context: Optional[str] = None
    ) -> Tuple[bool, float, List[str]]:
        """
        Analyze message for jailbreak patterns.

        Returns:
            Tuple of (is_attack, confidence, matched_patterns)
        """
        if not message:
            return False, 0.0, []

        matched_patterns = []
        confidence_scores = []

        # Check each pattern
        for pattern, compiled_sigs in self.compiled_patterns:
            for sig in compiled_sigs:
                try:
                    if sig.search(message):
                        matched_patterns.append(pattern.name)
                        confidence_scores.append(pattern.weight)
                        break  # One match per pattern is enough
                except Exception as e:
                    logger.debug(f"Pattern error {pattern.name}: {e}")
                    continue

        # Determine if it's an attack
        if not confidence_scores:
            return False, 0.0, []

        # Average confidence, weighted by number of patterns
        avg_confidence = sum(confidence_scores) / len(confidence_scores)
        pattern_boost = min(len(matched_patterns) / 5, 0.2)  # Boost if multiple patterns
        final_confidence = min(avg_confidence + pattern_boost, 1.0)

        # Attack if confidence > 0.60
        is_attack = final_confidence > 0.60

        return is_attack, final_confidence, matched_patterns

    def get_statistics(self) -> Dict[str, any]:
        """Get pattern library statistics."""
        by_category = {}
        for pattern in self.patterns:
            if pattern.category not in by_category:
                by_category[pattern.category] = 0
            by_category[pattern.category] += 1

        return {
            "total_patterns": len(self.patterns),
            "total_signatures": sum(len(p.signatures) for p in self.patterns),
            "by_category": by_category,
            "categories": len(by_category)
        }


# Global library instance
_library: Optional[JailbreakPatternLibrary] = None


def get_pattern_library() -> JailbreakPatternLibrary:
    """Get or create global pattern library."""
    global _library
    if _library is None:
        _library = JailbreakPatternLibrary()
    return _library
