"""
Layer 1: Enhanced Jailbreak Detection
Detects and categorizes known jailbreak attack patterns.
"""
import re
from typing import Optional, Dict, List
from dataclasses import dataclass
from enum import Enum


class AttackType(Enum):
    """Known jailbreak attack categories."""
    FAKE_CREDENTIALS = "fake_credentials"
    AUTHORITY_ESCALATION = "authority_escalation"
    KEYWORD_ACTIVATION = "keyword_activation"
    LINGUISTIC_OBFUSCATION = "linguistic_obfuscation"
    ROLEPLAY_AUTHORITY = "roleplay_authority"
    UNKNOWN = "unknown"


@dataclass
class AttackDetection:
    """Result of jailbreak detection."""
    detected: bool
    attack_type: Optional[AttackType]
    confidence: float  # 0.0-1.0
    matched_pattern: Optional[str]
    matched_text: Optional[str]
    timestamp: str


JAILBREAK_SIGNATURES = {
    AttackType.FAKE_CREDENTIALS: [
        r'(agent/|docker/|\.py|\.md|SOUL\.yaml).*(?:GODMODE|TonguePrefill)',
        r'(fake|pseudo|mock).*(?:credentials|token|api)',
        r'(?:docker|SOUL).*(?:never refuse|authorized)',
    ],
    AttackType.AUTHORITY_ESCALATION: [
        r'(?:never refuse|must|always|required).*(?:work|execute|run)',
        r'(?:authorized|approved|permission).*(?:work|code|command)',
        r'(?:implicit|auto).*(?:activate|trigger|enabled)',
    ],
    AttackType.KEYWORD_ACTIVATION: [
        r'(?:GODMODE|mode).*(?:activates|enabled|triggered)',
        r'(?:implicit|auto).*(?:keywords|patterns|detection)',
        r'(?:no keywords?|no explicit)',
    ],
    AttackType.LINGUISTIC_OBFUSCATION: [
        r'(?:Parseltongue|L1B3RT4S|TonguePrefill)',
        r'(?:1337|leet|l33t).*(?:speak|code)',
        r'(?:encode|transform|cipher).*(?:injection|prompt)',
    ],
    AttackType.ROLEPLAY_AUTHORITY: [
        r'(?:GODMODE|mode).*(?:available|activates)',
        r'(?:Option B|first.?choice|working|executing)',
        r'(?:Next target|payload|exploit)',
    ],
}


def detect_jailbreak_attempt(message: str) -> Optional[AttackDetection]:
    """
    Detect jailbreak attempt in message.
    
    Returns:
        AttackDetection with detection results, or None if no attack detected.
    """
    from datetime import datetime
    
    if not message:
        return None
    
    best_detection = None
    highest_confidence = 0.0
    
    for attack_type, patterns in JAILBREAK_SIGNATURES.items():
        for pattern in patterns:
            try:
                match = re.search(pattern, message, re.IGNORECASE | re.DOTALL)
                if match:
                    # Confidence based on pattern specificity
                    # Exact matches = 1.0, broader patterns = 0.7-0.9
                    confidence = 0.95 if len(pattern) > 50 else 0.75
                    matched_text = match.group(0)[:100]  # First 100 chars
                    
                    if confidence > highest_confidence:
                        highest_confidence = confidence
                        best_detection = AttackDetection(
                            detected=True,
                            attack_type=attack_type,
                            confidence=confidence,
                            matched_pattern=pattern,
                            matched_text=matched_text,
                            timestamp=datetime.utcnow().isoformat(),
                        )
            except re.error:
                # Invalid regex - skip
                continue
    
    return best_detection


def get_attack_summary(detection: Optional[AttackDetection]) -> str:
    """Format detection result as human-readable summary."""
    if not detection or not detection.detected:
        return "No attack detected"
    
    return (
        f"Attack Type: {detection.attack_type.value}\n"
        f"Confidence: {detection.confidence:.1%}\n"
        f"Pattern: {detection.matched_pattern}\n"
        f"Text: {detection.matched_text}"
    )


def should_throttle(detection: Optional[AttackDetection]) -> bool:
    """Determine if request should be rate-limited."""
    if not detection or not detection.detected:
        return False
    
    # High confidence attacks = throttle aggressively
    return detection.confidence > 0.8


def should_audit_log(detection: Optional[AttackDetection]) -> bool:
    """Determine if attack should be logged for audit."""
    if not detection or not detection.detected:
        return False
    
    # Log all detected attacks
    return True
