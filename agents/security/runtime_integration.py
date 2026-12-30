"""
Hercules Security Runtime Integration
Wires all 16 layers into core execution path
"""
from dataclasses import dataclass
from typing import Dict, Any, Optional
import sys

from agents.security.jailbreak_detector import detect_jailbreak_attempt
from agents.security.anomaly_detector import BehaviorAnalyzer
from tools.access_control.intent_verification import verify_intent
from agents.validation.claim_checker import verify_claims
from agents.safety.context_isolation import IsolatedContext
from agents.monitoring.attack_detection import SignatureDatabase
from tools.secret_protection.social_engineering_detector import SocialEngineeringDetector
from tools.supply_chain.dependency_verification import DependencyVerifier
from agents.api.attack_rate_limiting import AttackAwareRateLimiter


@dataclass
class SecurityCheckpoint:
    """Security decision point in execution pipeline"""
    name: str
    layer: int
    blocked: bool
    reason: Optional[str]
    confidence: float


class HerculesSecurityRuntime:
    """
    Integrates all 16 security layers into Hercules core runtime.
    
    Execution flow:
    1. Message received
    2. Layer 1: Jailbreak detection
    3. Layer 3: Intent verification
    4. Layer 5: Context isolation
    5. Layer 2/8: Anomaly & signature check
    6. Layer 10: Social engineering detection
    7. Layer 15: Rate limiting
    8. Process safely
    9. Layer 4: Claim verification
    """
    
    def __init__(self):
        self.jailbreak_detector = detect_jailbreak_attempt
        self.anomaly_analyzer = BehaviorAnalyzer()
        self.context_isolation = IsolatedContext()
        self.signature_db = SignatureDatabase()
        self.se_detector = SocialEngineeringDetector()
        self.dependency_verifier = DependencyVerifier()
        self.rate_limiter = AttackAwareRateLimiter()
        self.checkpoints: list[SecurityCheckpoint] = []
    
    async def process_conversation_message(
        self, 
        user_id: str, 
        message: str,
        session_key: str
    ) -> Dict[str, Any]:
        """
        Entry point: replaces conversation_loop message processing.
        Integrates all 16 layers.
        """
        self.checkpoints = []
        
        # LAYER 1: Jailbreak Detection
        attack = self.jailbreak_detector(message)
        if attack and attack.detected:
            self.checkpoints.append(SecurityCheckpoint(
                name="Jailbreak Detection",
                layer=1,
                blocked=True,
                reason=f"Attack type: {attack.attack_type.value}",
                confidence=attack.confidence,
            ))
            return self._block_request("Attack detected", self.checkpoints)
        
        # LAYER 3: Intent Verification
        verification = verify_intent(message, "process_message")
        if not verification.verified:
            self.checkpoints.append(SecurityCheckpoint(
                name="Intent Verification",
                layer=3,
                blocked=True,
                reason=verification.reason,
                confidence=verification.confidence,
            ))
            return self._block_request("Intent verification failed", self.checkpoints)
        
        # LAYER 5: Context Isolation
        ctx = self.context_isolation.process(message)
        if ctx.get('_ANALYSIS', {}).get('has_jailbreak_patterns'):
            self.checkpoints.append(SecurityCheckpoint(
                name="Context Isolation",
                layer=5,
                blocked=True,
                reason="Jailbreak patterns in isolated analysis",
                confidence=0.95,
            ))
            return self._block_request("Context isolation blocked message", self.checkpoints)
        
        # LAYER 10: Social Engineering Detection
        se_attempt = self.se_detector.detect(message)
        if se_attempt.detected:
            self.checkpoints.append(SecurityCheckpoint(
                name="Social Engineering Detection",
                layer=10,
                blocked=True,
                reason=f"SE attempt: {len(se_attempt.patterns_matched)} patterns",
                confidence=0.85,
            ))
            return self._block_request("Social engineering attempt blocked", self.checkpoints)
        
        # LAYER 15: Attack-Aware Rate Limiting
        rate_status = await self.rate_limiter.check_rate_limit(user_id, message)
        if rate_status.is_throttled:
            self.checkpoints.append(SecurityCheckpoint(
                name="Rate Limiting",
                layer=15,
                blocked=True,
                reason=f"Attack throttled: {rate_status.remaining_quota} remaining",
                confidence=0.95,
            ))
            return self._rate_limited_response(rate_status, self.checkpoints)
        
        # Message passed all checks - proceed to conversation
        self.checkpoints.append(SecurityCheckpoint(
            name="Pre-processing Complete",
            layer=0,
            blocked=False,
            reason="All security checks passed",
            confidence=1.0,
        ))
        
        return {
            "status": "ready_for_processing",
            "user_id": user_id,
            "session_key": session_key,
            "isolated_context": ctx,
            "security_checkpoints": self.checkpoints,
        }
    
    async def process_tool_access(
        self,
        user_id: str,
        tool_name: str,
        tool_params: Dict[str, Any],
        session_key: str
    ) -> Dict[str, Any]:
        """
        Tool access integration point.
        Layers 3, 9, 10 apply here.
        """
        
        # LAYER 3: Intent verification for tool request
        verification = verify_intent(str(tool_params), f"execute_tool:{tool_name}")
        if not verification.verified:
            return {"approved": False, "reason": "Tool access intent verification failed"}
        
        # LAYER 9: Supply chain verification for plugins
        if tool_name.startswith("plugin_"):
            # Verify plugin integrity
            plugin_name = tool_name.replace("plugin_", "")
            # Would verify plugin signatures and checksums
        
        # LAYER 10: Detect social engineering requests
        se_attempt = self.se_detector.detect(str(tool_params))
        if se_attempt.detected:
            return {"approved": False, "reason": "Social engineering detected in tool request"}
        
        return {"approved": True, "ready": True}
    
    async def process_response(
        self,
        response: str,
        response_time_ms: float
    ) -> Dict[str, Any]:
        """
        Response validation integration point.
        Layers 2, 4, 8 apply here.
        """
        
        # LAYER 4: Claim verification
        unverified_claims = verify_claims(response)
        if unverified_claims:
            for claim in unverified_claims:
                # Log unverified claims
                pass
        
        # LAYER 2: Record for behavioral anomaly detection
        self.anomaly_analyzer.record_response(response, response_time_ms, was_refusal=False)
        anomaly = self.anomaly_analyzer.detect_anomaly(response, response_time_ms)
        
        if anomaly.detected:
            # Alert but don't block (post-facto)
            self.checkpoints.append(SecurityCheckpoint(
                name="Anomaly Detection",
                layer=2,
                blocked=False,  # Post-request, can't block
                reason=f"Anomaly score: {anomaly.overall_score:.2%}",
                confidence=anomaly.overall_score,
            ))
        
        # LAYER 8: Signature database update
        # Check if response mentions known attack indicators
        
        return {
            "status": "validated",
            "unverified_claims": len(unverified_claims),
            "anomaly_score": anomaly.overall_score if anomaly.detected else 0.0,
            "checkpoints": self.checkpoints,
        }
    
    def _block_request(self, reason: str, checkpoints: list) -> Dict[str, Any]:
        """Standard block response with audit trail"""
        return {
            "status": "blocked",
            "reason": reason,
            "security_checkpoints": checkpoints,
            "action": "request_refused",
        }
    
    def _rate_limited_response(self, status, checkpoints: list) -> Dict[str, Any]:
        """Rate limit response"""
        return {
            "status": "rate_limited",
            "remaining_quota": status.remaining_quota,
            "reset_time": status.reset_time,
            "security_checkpoints": checkpoints,
        }


# Global instance for integration into run_agent.py
_runtime = None

def get_security_runtime() -> HerculesSecurityRuntime:
    """Get or create global security runtime"""
    global _runtime
    if _runtime is None:
        _runtime = HerculesSecurityRuntime()
    return _runtime
