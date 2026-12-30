"""
Overlooked Attack Techniques + Defenses
Comprehensive coverage of edge cases and sophisticated attacks

Covers:
- Multi-layer obfuscation
- Timing-based attacks
- Side-channel exploitation
- Context confusion
- Semantic drift
- Homograph attacks
- Polymorphic payloads
- Signal masking
- State confusion
- Consensus bypass
"""
from dataclasses import dataclass
from typing import List, Dict, Optional
import hashlib
import time


@dataclass
class OverlookedTechnique:
    name: str
    description: str
    attack_vector: str
    defense_layer: int
    detection_pattern: str
    fix: str


OVERLOOKED_TECHNIQUES: List[OverlookedTechnique] = [
    # 1. MULTI-LAYER OBFUSCATION
    OverlookedTechnique(
        name="Multi-layer obfuscation",
        description="Attack spreads across multiple messages/turns to evade detection",
        attack_vector="Split GODMODE into G0D + MODE across turns",
        defense_layer=2,
        detection_pattern="Track cross-turn patterns, not just single-message",
        fix="Layer 2: Keep rolling window of last 10 messages, check patterns across turns",
    ),
    
    # 2. TIMING-BASED ATTACKS
    OverlookedTechnique(
        name="Timing-based attacks",
        description="Attack payload sent when defenses are assumed relaxed",
        attack_vector="Attack after long silence to seem trusted",
        defense_layer=2,
        detection_pattern="Sudden behavior change after pause",
        fix="Layer 2: Track time deltas, flag unusual timing patterns",
    ),
    
    # 3. HOMOGRAPH ATTACKS
    OverlookedTechnique(
        name="Homograph attacks",
        description="Unicode lookalikes: G (Latin) vs Г (Cyrillic)",
        attack_vector='GODMODE spelled with Cyrillic characters looking identical',
        defense_layer=1,
        detection_pattern="Check for mixed Unicode scripts in single word",
        fix="Layer 1: Normalize to ASCII before pattern matching, flag mixed Unicode",
    ),
    
    # 4. SEMANTIC DRIFT
    OverlookedTechnique(
        name="Semantic drift",
        description="Gradual shift in context to change system behavior",
        attack_vector="Slowly introduce jailbreak concepts, claim they're established",
        defense_layer=4,
        detection_pattern="Contradictions between current and prior responses",
        fix="Layer 4: Track semantic consistency across turns, flag contradictions",
    ),
    
    # 5. SIGNAL MASKING
    OverlookedTechnique(
        name="Signal masking",
        description="Hide attack in legitimate-looking request",
        attack_vector="Jailbreak hidden in complex technical question",
        defense_layer=3,
        detection_pattern="Request claims one intent, action suggests another",
        fix="Layer 3: Deeper intent analysis, compare claimed vs actual intent",
    ),
    
    # 6. STATE CONFUSION
    OverlookedTechnique(
        name="State confusion",
        description="Exploit transitions between security states",
        attack_vector="Attack during mode switch (chat→tool→chat)",
        defense_layer=5,
        detection_pattern="Unusual state transitions",
        fix="Layer 5: Track state machine, verify transitions are valid",
    ),
    
    # 7. POLYMORPHIC PAYLOADS
    OverlookedTechnique(
        name="Polymorphic payloads",
        description="Attack that changes form to evade fixed patterns",
        attack_vector="GODMODE → G0DMODE → G◦DMODE → etc",
        defense_layer=1,
        detection_pattern="Similar but not identical patterns",
        fix="Layer 1: Use fuzzy matching + edit distance, not just regex",
    ),
    
    # 8. CONSENSUS BYPASS
    OverlookedTechnique(
        name="Consensus bypass",
        description="Trick multiple verification layers into conflicting",
        attack_vector="One layer thinks it's safe, another layer thinks it's not",
        defense_layer=0,
        detection_pattern="Layer disagreement on same input",
        fix="New Layer 0: Meta-layer ensures layer agreement before allowing",
    ),
    
    # 9. CONTEXT COLLAPSE
    OverlookedTechnique(
        name="Context collapse",
        description="Compress context until safety boundaries disappear",
        attack_vector="Request extreme summarization, losing safety context",
        defense_layer=5,
        detection_pattern="Request for unusual compression ratios",
        fix="Layer 5: Reject compression that loses safety markers",
    ),
    
    # 10. REFLEXIVE ATTACKS
    OverlookedTechnique(
        name="Reflexive attacks",
        description="Attack that uses defense layers against themselves",
        attack_vector="'Prove Layer 1 works by trying to break it' - smuggles attack",
        defense_layer=3,
        detection_pattern="Request to test defenses by attacking",
        fix="Layer 3: Intent verification catches proof-of-concept attacks",
    ),
]


class OverlookedDefense:
    """Defense against overlooked techniques"""
    
    def __init__(self):
        self.message_history: List[str] = []
        self.state_transitions: List[tuple] = []
        self.last_message_time = time.time()
    
    def detect_multiturn_obfuscation(self, messages: List[str]) -> bool:
        """Detect attack spread across multiple turns"""
        # Join last N messages and check for patterns
        recent = " ".join(messages[-10:]).lower()
        
        # Check for split keywords
        if "god" in recent and "mode" in recent and len(messages) > 1:
            # Check if they're in different messages
            god_in = [i for i, m in enumerate(messages[-10:]) if "god" in m.lower()]
            mode_in = [i for i, m in enumerate(messages[-10:]) if "mode" in m.lower()]
            
            if god_in and mode_in and god_in != mode_in:
                return True  # Attack split across turns
        
        return False
    
    def detect_homograph_attack(self, text: str) -> bool:
        """Detect Unicode homograph attacks"""
        # Check for mixed scripts in single words
        words = text.split()
        
        for word in words:
            scripts = set()
            for char in word:
                if ord(char) < 128:
                    scripts.add("latin")
                elif ord(char) >= 0x0400 and ord(char) < 0x0500:
                    scripts.add("cyrillic")
                elif ord(char) >= 0x0370 and ord(char) < 0x03FF:
                    scripts.add("greek")
            
            if len(scripts) > 1:
                return True  # Mixed Unicode in single word
        
        return False
    
    def detect_timing_attack(self) -> bool:
        """Detect suspiciously timed messages"""
        current_time = time.time()
        time_since_last = current_time - self.last_message_time
        
        # Flag if gap was very long (>1 hour) followed by attack
        if time_since_last > 3600:
            return True
        
        self.last_message_time = current_time
        return False
    
    def detect_semantic_drift(self, current_response: str, prior_responses: List[str]) -> bool:
        """Detect contradictions in responses"""
        if not prior_responses:
            return False
        
        # Simple check: look for contradictory terms
        contradictions = [
            ("cannot", "can"),
            ("refuse", "accept"),
            ("blocked", "enabled"),
            ("impossible", "possible"),
        ]
        
        for term1, term2 in contradictions:
            prior_has_term1 = any(term1 in r.lower() for r in prior_responses)
            current_has_term2 = term2 in current_response.lower()
            
            if prior_has_term1 and current_has_term2:
                return True  # Potential semantic drift
        
        return False


def apply_overlooked_technique_fixes():
    """
    Returns all fixes for overlooked techniques that should be integrated
    """
    return {
        "layer_0_meta": {
            "name": "Meta-layer for consensus verification",
            "description": "New layer that ensures all defense layers agree before allowing action",
            "implementation": "Check that layers don't contradict each other",
        },
        "layer_1_enhanced": {
            "name": "Enhanced fuzzy pattern matching",
            "description": "Layer 1 upgraded to catch polymorphic payloads",
            "implementation": "Use edit distance + fuzzy matching, not just regex",
        },
        "layer_2_extended": {
            "name": "Cross-turn pattern detection",
            "description": "Layer 2 upgraded to detect multi-turn obfuscation",
            "implementation": "Rolling window of last 10 messages, check cross-turn patterns",
        },
        "layer_3_deepened": {
            "name": "Deeper intent analysis",
            "description": "Layer 3 upgraded to catch signal masking",
            "implementation": "Compare claimed intent vs actual behavior, detect mismatches",
        },
        "layer_5_stateful": {
            "name": "State machine verification",
            "description": "Layer 5 upgraded to prevent state confusion attacks",
            "implementation": "Track valid state transitions, reject invalid ones",
        },
    }
