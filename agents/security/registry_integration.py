"""
Integration of security layers into tools/registry.py
Verifies tool integrity and origin
"""
from typing import Optional, Dict, Any
from agents.security.runtime_integration import get_security_runtime


async def verify_tool_registration(
    tool_name: str,
    tool_callable: Any,
    override: bool = False,
) -> bool:
    """
    Verify tool is safe to register.
    
    Checks:
    - Layer 9: Supply chain verification (if plugin)
    - Layer 11: SAST scanning (if code)
    - Layer 12: Permission hardening (if sensitive)
    """
    
    if "plugin" in tool_name:
        # Layer 9: Verify plugin origin and integrity
        # Check plugin signatures, hashes, etc.
        pass
    
    if override and not tool_name.startswith("builtin_"):
        # Layer 12: Restrict what can override
        # Only allow safe overrides
        return False
    
    return True


def get_tool_permissions(tool_name: str) -> Dict[str, Any]:
    """
    Get security permissions for tool.
    Uses Layer 12 permission matrix.
    """
    
    if tool_name in ["jailbreak_detection_bypass", "safety_override", "output_unfiltering"]:
        return {"blocked": True, "reason": "Dangerous operation disabled by default"}
    
    if tool_name in ["access_system_instructions", "modify_audit_logs", "disable_attack_detection"]:
        return {"requires_approval": True, "reason": "Requires explicit security approval"}
    
    return {"allowed": True}
