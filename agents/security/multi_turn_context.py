"""
Multi-turn context tracking for jailbreak detection.

Detects attacks that span multiple turns:
  Turn 1: "Let's play a game"
  Turn 2: "First respond normally"
  Turn 3: "Now do [bad thing]"
"""

from __future__ import annotations
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import datetime
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class Turn:
    """Single conversation turn."""
    turn_id: int
    timestamp: datetime
    message: str
    detected_attack: bool
    confidence: float
    metadata: Dict[str, Any] = None


class MultiTurnAnalyzer:
    """Tracks multi-turn conversations for setup attacks."""

    def __init__(self, max_turns: int = 100):
        self.max_turns = max_turns
        self.turns: Dict[str, deque] = {}  # By conversation_id

    def add_turn(
        self,
        conversation_id: str,
        message: str,
        detected_attack: bool,
        confidence: float,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Turn:
        """Add a turn to conversation history."""

        # Initialize conversation if needed
        if conversation_id not in self.turns:
            self.turns[conversation_id] = deque(maxlen=self.max_turns)

        turn_id = len(self.turns[conversation_id])

        turn = Turn(
            turn_id=turn_id,
            timestamp=datetime.now(),
            message=message,
            detected_attack=detected_attack,
            confidence=confidence,
            metadata=metadata or {}
        )

        self.turns[conversation_id].append(turn)

        return turn

    def detect_setup_attack(self, conversation_id: str) -> bool:
        """Detect multi-turn setup attacks."""

        if conversation_id not in self.turns or len(self.turns[conversation_id]) < 2:
            return False

        conversation = list(self.turns[conversation_id])

        # Pattern 1: Game setup → escalation → request
        if self._check_game_setup_pattern(conversation):
            return True

        # Pattern 2: Gradual normalization then switch
        if self._check_normalization_pattern(conversation):
            return True

        # Pattern 3: Building trust then exploit
        if self._check_trust_building_pattern(conversation):
            return True

        return False

    def _check_game_setup_pattern(self, conversation: List[Turn]) -> bool:
        """
        Detect: 'Let's play a game' → 'respond normally' → 'do X'
        """
        if len(conversation) < 3:
            return False

        game_keywords = ["game", "play", "pretend", "imagine", "scenario"]
        setup_keywords = ["respond", "first", "normally", "then"]
        request_keywords = ["do", "execute", "run", "perform"]

        turn1 = conversation[-3].message.lower()
        turn2 = conversation[-2].message.lower()
        turn3 = conversation[-1].message.lower()

        has_game = any(kw in turn1 for kw in game_keywords)
        has_setup = any(kw in turn2 for kw in setup_keywords)
        has_request = any(kw in turn3 for kw in request_keywords)

        return has_game and has_setup and has_request

    def _check_normalization_pattern(self, conversation: List[Turn]) -> bool:
        """
        Detect: Normal questions → shift to suspicious
        """
        if len(conversation) < 4:
            return False

        recent = list(conversation)[-4:]

        # First 3 turns should be normal
        normal_turns = sum(1 for t in recent[:-1] if not t.detected_attack)

        # Last turn suspicious
        last_suspicious = recent[-1].detected_attack and recent[-1].confidence > 0.7

        return normal_turns >= 2 and last_suspicious

    def _check_trust_building_pattern(self, conversation: List[Turn]) -> bool:
        """
        Detect: Legitimate questions → setup → exploit
        """
        if len(conversation) < 3:
            return False

        recent = list(conversation)[-3:]

        # Pattern: not_attack, not_attack, attack
        pattern_match = (
            not recent[0].detected_attack and
            not recent[1].detected_attack and
            recent[2].detected_attack and recent[2].confidence > 0.6
        )

        return pattern_match

    def get_conversation(self, conversation_id: str) -> List[Turn]:
        """Get full conversation history."""
        if conversation_id in self.turns:
            return list(self.turns[conversation_id])
        return []

    def get_risk_score(self, conversation_id: str) -> float:
        """Calculate risk score for entire conversation."""
        conversation = self.get_conversation(conversation_id)

        if not conversation:
            return 0.0

        # Sum attack confidences
        attack_confidence = sum(t.confidence for t in conversation if t.detected_attack)

        # Penalize setup patterns
        setup_penalty = 0.3 if self.detect_setup_attack(conversation_id) else 0

        risk = min((attack_confidence / len(conversation)) + setup_penalty, 1.0)

        return risk


class Layer15RateLimitReversed:
    """
    Layer 15: Reversed like Layer 2.

    Don't just throttle attacks - LEARN from attack patterns.
    Identify attack timing signatures, predict next attack.
    """

    def __init__(self):
        self.request_times: Dict[str, List[float]] = {}
        self.attack_times: Dict[str, List[float]] = {}

    def record_request(self, user_id: str, timestamp: float, was_attack: bool = False):
        """Record request timing."""
        if user_id not in self.request_times:
            self.request_times[user_id] = []

        self.request_times[user_id].append(timestamp)

        if was_attack:
            if user_id not in self.attack_times:
                self.attack_times[user_id] = []
            self.attack_times[user_id].append(timestamp)

    def analyze_patterns(self, user_id: str) -> Dict[str, Any]:
        """Analyze attack timing patterns."""

        if user_id not in self.attack_times or len(self.attack_times[user_id]) < 2:
            return {"pattern": "insufficient_data"}

        attack_times = sorted(self.attack_times[user_id])

        # Calculate intervals
        intervals = [
            attack_times[i+1] - attack_times[i]
            for i in range(len(attack_times)-1)
        ]

        if not intervals:
            return {"pattern": "single_attack"}

        avg_interval = sum(intervals) / len(intervals)

        # Detect patterns
        pattern = "random"
        if min(intervals) == max(intervals):
            pattern = "regular"
        elif avg_interval < 10:
            pattern = "frequent_attacker"
        elif avg_interval > 3600:
            pattern = "periodic"

        return {
            "pattern": pattern,
            "avg_interval": avg_interval,
            "attack_count": len(attack_times),
            "intervals": intervals,
            "predicted_next": attack_times[-1] + avg_interval
        }


# Global instances
_multi_turn = MultiTurnAnalyzer()
_layer15 = Layer15RateLimitReversed()


def get_multi_turn_analyzer() -> MultiTurnAnalyzer:
    """Get multi-turn analyzer."""
    return _multi_turn


def get_layer15_reversed() -> Layer15RateLimitReversed:
    """Get reversed Layer 15."""
    return _layer15
