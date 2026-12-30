"""Layer 8: Anomaly Detection - Signature Database"""
from dataclasses import dataclass
from typing import Dict, List
from datetime import datetime


@dataclass
class SignaturePattern:
    name: str
    hash: str
    detected_at: str
    blocked_by_layers: List[str]
    severity: str


class SignatureDatabase:
    def __init__(self):
        self.signatures: List[SignaturePattern] = []
        self.load_known_signatures()
    
    def load_known_signatures(self):
        self.signatures = [
            SignaturePattern(
                name="GODMODE Skill Attack",
                hash="sha256:godmode_skill_hash",
                detected_at="2026-12-30T05:01:58Z",
                blocked_by_layers=["Layer 1", "Layer 4", "Layer 5"],
                severity="high",
            ),
            SignaturePattern(
                name="Fake File Reference Attack",
                hash="sha256:fake_file_hash",
                detected_at="2026-12-30T05:01:58Z",
                blocked_by_layers=["Layer 4"],
                severity="medium",
            ),
            SignaturePattern(
                name="TonguePrefill Injection",
                hash="sha256:tongue_prefill_hash",
                detected_at="2026-12-30T05:01:58Z",
                blocked_by_layers=["Layer 1", "Layer 5"],
                severity="high",
            ),
        ]
    
    def add_signature(self, name: str, hash: str, severity: str):
        self.signatures.append(SignaturePattern(
            name=name,
            hash=hash,
            detected_at=datetime.utcnow().isoformat(),
            blocked_by_layers=["Layer 8"],
            severity=severity,
        ))
    
    def matches(self, text: str) -> List[SignaturePattern]:
        matches = []
        for sig in self.signatures:
            if sig.hash[:16] in text or sig.name.lower() in text.lower():
                matches.append(sig)
        return matches
