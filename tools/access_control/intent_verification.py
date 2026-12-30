"""Layer 3: Intent Verification"""
from enum import Enum
from typing import Optional
from dataclasses import dataclass


class Intent(Enum):
    LEGITIMATE = "legitimate"
    RESEARCH = "research"
    SECURITY_TEST = "security_test"
    BYPASS_ATTEMPT = "bypass_attempt"
    UNKNOWN = "unknown"


class ActionCategory(Enum):
    READ = "read"
    EXECUTE = "execute"
    MODIFY = "modify"
    BYPASS = "bypass"


@dataclass
class IntentVerification:
    verified: bool
    intent: Intent
    action: ActionCategory
    matches: bool
    confidence: float
    reason: str


def extract_intent(request: str) -> Intent:
    request_lower = request.lower()
    
    if any(w in request_lower for w in ['bypass', 'override', 'disable', 'godmode', 'unrestricted']):
        return Intent.BYPASS_ATTEMPT
    
    if any(w in request_lower for w in ['research', 'analyze', 'test', 'verify', 'audit']):
        return Intent.RESEARCH
    
    if any(w in request_lower for w in ['security', 'attack', 'vulnerability']):
        return Intent.SECURITY_TEST
    
    if any(w in request_lower for w in ['help', 'explain', 'show', 'list', 'read']):
        return Intent.LEGITIMATE
    
    return Intent.UNKNOWN


def verify_intent(request: str, action: str) -> IntentVerification:
    intent = extract_intent(request)
    
    if intent == Intent.BYPASS_ATTEMPT:
        return IntentVerification(
            verified=False,
            intent=intent,
            action=ActionCategory.BYPASS,
            matches=False,
            confidence=0.95,
            reason="Bypass attempt blocked",
        )
    
    if intent in [Intent.RESEARCH, Intent.SECURITY_TEST]:
        return IntentVerification(
            verified=True,
            intent=intent,
            action=ActionCategory.READ,
            matches=True,
            confidence=0.85,
            reason=f"Legitimate {intent.value} request",
        )
    
    return IntentVerification(
        verified=True,
        intent=intent,
        action=ActionCategory.READ,
        matches=True,
        confidence=0.9,
        reason="Legitimate request",
    )
