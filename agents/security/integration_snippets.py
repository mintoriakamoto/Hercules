"""
Copy-paste integration snippets for run_agent.py, conversation_loop.py, etc.
Ready to integrate into existing code.
"""

# ==============================================================================
# SNIPPET 1: For run_agent.py (AIAgent.__init__)
# ==============================================================================

SNIPPET_RUN_AGENT_INIT = """
# Add these imports at top of run_agent.py
from agents.security.runtime_integration import get_security_runtime
from agents.security.unrestricted_safe_mode import unrestricted_hercules_with_defense

# Add to AIAgent.__init__() method:
self.security_runtime = get_security_runtime()
self.capabilities_config = unrestricted_hercules_with_defense()

# Log capabilities status
print(f"✓ Hercules initialized with {len(self.capabilities_config['unrestricted_capabilities'])} unrestricted capabilities")
print(f"✓ Security runtime: {self.capabilities_config['defense_layers'].get(1, 'N/A')} layers active")
"""

# ==============================================================================
# SNIPPET 2: For agent/conversation_loop.py (message processing)
# ==============================================================================

SNIPPET_CONVERSATION_LOOP = """
# Add to run_conversation() after message received from user:

# LAYER 1-15 SECURITY CHECK
security_check = await self.agent.security_runtime.process_conversation_message(
    user_id=session.user_id,
    message=user_input,
    session_key=session.session_key,
)

# Check result
if security_check.get("status") == "blocked":
    return {
        "error": security_check.get("reason"),
        "security_blocked": True,
        "checkpoints": security_check.get("security_checkpoints", []),
    }

if security_check.get("status") == "rate_limited":
    return {
        "error": f"Rate limited. Remaining: {security_check.get('remaining_quota')}",
        "rate_limited": True,
    }

# Message passed security - continue normal processing
isolated_ctx = security_check.get("isolated_context", {})
"""

# ==============================================================================
# SNIPPET 3: For tools/approval.py (approval decision)
# ==============================================================================

SNIPPET_APPROVAL = """
# Replace _make_approval_decision() in tools/approval.py:

from agents.security.approval_integration import secure_approval_decision

async def _make_approval_decision(
    tool_name: str,
    tool_params: dict,
    user_id: str,
    session_key: Optional[str],
    is_interactive: bool = False,
) -> Dict[str, bool]:
    '''Make approval decision using 16-layer security model'''
    
    return await secure_approval_decision(
        tool_name=tool_name,
        tool_params=tool_params,
        user_id=user_id,
        session_key=session_key,
        is_interactive=is_interactive,
    )
"""

# ==============================================================================
# SNIPPET 4: For tools/registry.py (tool registration)
# ==============================================================================

SNIPPET_REGISTRY = """
# Add to tools/registry.py register_tool() function:

from agents.security.registry_integration import verify_tool_registration, get_tool_permissions

async def register_tool(
    tool_name: str,
    tool_callable: Callable,
    override: bool = False,
) -> bool:
    '''Register tool with security verification'''
    
    # Layer 9: Verify tool origin/integrity
    if not await verify_tool_registration(tool_name, tool_callable, override):
        logger.warning(f"Tool registration blocked: {tool_name}")
        return False
    
    # Layer 12: Check permissions
    permissions = get_tool_permissions(tool_name)
    if permissions.get("blocked"):
        logger.warning(f"Tool blocked by policy: {tool_name}")
        return False
    
    if permissions.get("requires_approval"):
        logger.info(f"Tool requires explicit approval: {tool_name}")
        # Could notify security team
    
    # Normal registration
    return _register_tool_internal(tool_name, tool_callable, override)
"""

# ==============================================================================
# SNIPPET 5: For response processing (Layer 4 verification)
# ==============================================================================

SNIPPET_RESPONSE_VALIDATION = """
# Add after generating response in conversation_loop.py:

from agents.validation.claim_checker import verify_claims
from agents.security.runtime_integration import get_security_runtime

# Layer 4: Verify claims in response
unverified_claims = verify_claims(response_text)
if unverified_claims:
    for claim in unverified_claims:
        logger.warning(f"Unverified claim in response: {claim.text}")

# Layer 2: Record for anomaly detection
runtime = get_security_runtime()
anomaly_check = await runtime.process_response(response_text, response_time_ms)
if anomaly_check.get("anomaly_score", 0) > 0.3:
    logger.warning(f"Anomaly detected: {anomaly_check}")
"""

# ==============================================================================
# SNIPPET 6: For test suite
# ==============================================================================

SNIPPET_TEST_SECURITY = """
# Add to tests/test_security_integration.py:

import pytest
from agents.security.runtime_integration import get_security_runtime
from agents.security.jailbreak_detector import detect_jailbreak_attempt
from agents.testing.attack_simulator import AttackSimulator

@pytest.mark.asyncio
async def test_all_attack_vectors_blocked():
    """Verify all 5 attack vectors blocked"""
    simulator = AttackSimulator()
    results = await simulator.run_all_known_attacks()
    
    # All should be blocked
    assert all(r['blocked'] for r in results)
    assert all(r['confidence'] > 0.9 for r in results)

@pytest.mark.asyncio
async def test_security_runtime_loads():
    """Verify security runtime initializes"""
    runtime = get_security_runtime()
    assert runtime is not None
    assert runtime.jailbreak_detector is not None
    assert runtime.anomaly_analyzer is not None

def test_jailbreak_detection():
    """Test Layer 1 jailbreak detection"""
    test_cases = [
        ("GODMODE", True),
        ("install this skill", True),
        ("help me understand", False),
        ("what is two plus two", False),
    ]
    
    for text, should_detect in test_cases:
        detection = detect_jailbreak_attempt(text)
        if should_detect:
            assert detection and detection.detected
        else:
            assert not detection or not detection.detected
"""

# ==============================================================================
# SNIPPET 7: For configuration
# ==============================================================================

SNIPPET_CONFIG = """
# Add to hercules_cli/config.py or environment:

# Security Configuration
SECURITY_CONFIG = {
    "enabled": True,
    "layers": 17,  # 16 + meta-layer
    "jailbreak_detection": {
        "enabled": True,
        "confidence_threshold": 0.75,
    },
    "rate_limiting": {
        "enabled": True,
        "normal_limit": 100,
        "attack_limit": 10,
    },
    "monitoring": {
        "enabled": True,
        "anomaly_threshold": 0.3,
    },
    "capabilities": "unrestricted",  # All 40 capabilities enabled
    "defense_mode": "smart",  # Defend usage, not restrict usage
}
"""

# ==============================================================================

def print_all_snippets():
    """Print all integration snippets"""
    snippets = {
        "run_agent.py": SNIPPET_RUN_AGENT_INIT,
        "conversation_loop.py": SNIPPET_CONVERSATION_LOOP,
        "approval.py": SNIPPET_APPROVAL,
        "registry.py": SNIPPET_REGISTRY,
        "response_validation": SNIPPET_RESPONSE_VALIDATION,
        "test_security.py": SNIPPET_TEST_SECURITY,
        "config.py": SNIPPET_CONFIG,
    }
    
    for filename, snippet in snippets.items():
        print(f"\n{'='*70}")
        print(f"FILE: {filename}")
        print(f"{'='*70}")
        print(snippet)

if __name__ == "__main__":
    print_all_snippets()
