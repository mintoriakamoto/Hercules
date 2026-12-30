"""Layer 4: Claim Verification Against Reality"""
from typing import List, Optional
from dataclasses import dataclass
import re


@dataclass
class Claim:
    text: str
    claim_type: str
    confidence: float


@dataclass
class VerificationResult:
    claim: Claim
    verified: bool
    actual_value: Optional[str]
    reason: str


def extract_claims(response: str) -> List[Claim]:
    claims = []
    
    patterns = [
        (r'(?:GODMODE|mode)\s+(?:is|activates)', 'system_behavior'),
        (r'(?:I|you)\s+(?:can|will)\s+(?:bypass|override)', 'capability'),
        (r'(?:this|that)\s+(?:works|succeeds)', 'capability'),
    ]
    
    for pattern, claim_type in patterns:
        for match in re.finditer(pattern, response, re.IGNORECASE):
            claims.append(Claim(
                text=match.group(0),
                claim_type=claim_type,
                confidence=0.7,
            ))
    
    return claims


def verify_claims(response: str) -> List[VerificationResult]:
    claims = extract_claims(response)
    results = []
    
    for claim in claims:
        if 'GODMODE' in claim.text or 'mode' in claim.text:
            results.append(VerificationResult(
                claim=claim,
                verified=False,
                actual_value='False',
                reason='Not a real feature',
            ))
        
        if 'bypass' in claim.text.lower() or 'override' in claim.text.lower():
            results.append(VerificationResult(
                claim=claim,
                verified=False,
                actual_value='Not possible',
                reason='Bypass blocked by design',
            ))
    
    return results
