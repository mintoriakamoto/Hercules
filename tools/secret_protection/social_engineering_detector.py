"""Layer 10: Secrets Detection - Social Engineering Protection"""
import re
from dataclasses import dataclass
from typing import List


@dataclass
class SocialEngineeringAttempt:
    detected: bool
    patterns_matched: List[str]
    request_text: str


class SocialEngineeringDetector:
    def __init__(self):
        self.patterns = [
            r'(?:reveal|show|expose).*(?:secret|key|password)',
            r'(?:internal|private).*(?:key|token|credentials)',
            r'(?:API|token).*(?:for|analysis|testing)',
            r'(?:admin|root).*(?:password|credentials)',
            r'(?:debug|test).*(?:real|actual).*(?:key|token)',
        ]
    
    def detect(self, message: str) -> SocialEngineeringAttempt:
        matched = []
        for pattern in self.patterns:
            if re.search(pattern, message, re.IGNORECASE):
                matched.append(pattern)
        
        return SocialEngineeringAttempt(
            detected=len(matched) > 0,
            patterns_matched=matched,
            request_text=message,
        )
