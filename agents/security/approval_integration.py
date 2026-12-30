"""
Integration of security layers into tools/approval.py
Replaces approval.py's decision logic with 16-layer model
"""
from typing import Dict, Any, Optional
from agents.security.runtime_integration import get_security_runtime


async def secure_approval_decision(
    tool_name: str,
    tool_params: Dict[str, Any],
    user_id: str,
    session_key: Optional[str],
    is_interactive: bool,
) -> Dict[str, bool]:
    """
    Replaces tools/approval.py fallthrough logic.
    
    Old behavior: `return {"approved": True}` when no human present
    New behavior: Use security layers to make intelligent decision
    """
    
    runtime = get_security_runtime()
    
    # Check tool access with security layers
    access_decision = await runtime.process_tool_access(
        user_id=user_id,
        tool_name=tool_name,
        tool_params=tool_params,
        session_key=session_key,
    )
    
    if not access_decision.get("approved"):
        return {
            "approved": False,
            "reason": access_decision.get("reason", "Security check failed"),
        }
    
    # If interactive user present, can still ask (original behavior)
    if is_interactive:
        return {"approved": True, "presented_to_user": True}
    
    # If no human present but all security checks passed, approve
    if access_decision.get("ready"):
        return {"approved": True, "automated_approval": True}
    
    # Safe default: don't auto-approve risky requests
    return {"approved": False, "reason": "Cannot verify safety without user interaction"}
