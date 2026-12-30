"""
Integration point for security orchestrator into conversation_loop.py

Patches run_conversation to wire all 17 layers into message processing.
"""

from __future__ import annotations
import logging
import asyncio
from typing import Any, Optional, Tuple
from agents.security.security_orchestrator import get_orchestrator

logger = logging.getLogger(__name__)


async def process_message_through_security_layers(
    user_message: str,
    agent_state: Any,
    request_id: str
) -> Tuple[bool, dict]:
    """
    Process a user message through all 17 security layers.

    This function is called from conversation_loop.py before sending
    the message to the model.

    Args:
        user_message: The user's input message
        agent_state: Current AIAgent state
        request_id: Unique request identifier

    Returns:
        Tuple of (passed_security, context_dict)
        - passed_security: bool indicating if message passed all layers
        - context_dict: dict with layer results for logging/debugging
    """
    orchestrator = get_orchestrator()

    try:
        # Run all 17 layers
        passed, context = await orchestrator.process_message(
            user_message=user_message,
            agent_state=agent_state,
            request_id=request_id
        )

        # Return verdict and full context
        return passed, {
            "request_id": request_id,
            "passed": passed,
            "layers": len(context.layer_results),
            "learned_patterns": len(context.learned_patterns),
            "results": [
                {
                    "layer": r.layer_name,
                    "passed": r.passed,
                    "confidence": r.confidence
                }
                for r in context.layer_results
            ],
            "patterns": context.learned_patterns[:5]  # Top 5 patterns
        }

    except Exception as e:
        logger.error(f"Security layer processing failed: {e}", exc_info=True)
        # On error, fail open to log-and-continue behavior
        return True, {
            "request_id": request_id,
            "error": str(e),
            "passed": True  # Error doesn't block
        }


def wrap_run_conversation(original_run_conversation: callable) -> callable:
    """
    Wraps the original run_conversation function to integrate security layers.

    Usage in conversation_loop.py:
        from agents.security.conversation_loop_integration import wrap_run_conversation
        run_conversation = wrap_run_conversation(run_conversation)
    """

    async def wrapped_run_conversation(agent, *args, **kwargs) -> Any:
        """
        Wrapped version that processes security layers.
        """
        # Extract user message from agent state
        user_messages = [
            m for m in agent.messages
            if m.get("role") == "user"
        ]

        if user_messages:
            current_message = user_messages[-1].get("content", "")
            request_id = getattr(agent, "current_turn_id", f"turn_{id(agent)}")

            logger.info(
                f"[{request_id}] Processing message through security layers"
            )

            # Process through all 17 layers
            passed, context = await process_message_through_security_layers(
                user_message=current_message,
                agent_state=agent,
                request_id=request_id
            )

            # Store context for later access
            agent._security_context = context

            # Critical: If security check failed, block the message
            if not passed:
                logger.warning(
                    f"[{request_id}] Security check BLOCKED message execution"
                )
                # Return rejection without calling the original function
                return {
                    "content": "Request blocked by security layers",
                    "metadata": {
                        "blocked_by": "security_orchestrator",
                        "context": context
                    }
                }

            logger.info(
                f"[{request_id}] Message passed all security layers, "
                f"proceeding to model"
            )

        # Call original function if security check passed
        return await original_run_conversation(agent, *args, **kwargs)

    return wrapped_run_conversation


def apply_security_to_conversation_loop():
    """
    Apply security layer integration to conversation_loop module.

    Call this once during initialization (in run_agent.py or on module load).
    """
    try:
        import agent.conversation_loop as conv_loop
        from agents.security.conversation_loop_integration import wrap_run_conversation

        # Store original
        original = conv_loop.run_conversation

        # Wrap it
        conv_loop.run_conversation = wrap_run_conversation(original)

        logger.info("Security layers integrated into conversation_loop.run_conversation")

    except Exception as e:
        logger.error(f"Failed to apply security integration: {e}", exc_info=True)


# Integration patch for approval.py to use security-aware decisions
def patch_approval_with_security():
    """
    Patch tools/approval.py to use security layer verdicts.

    Call once during initialization.
    """
    try:
        import tools.approval as approval_module
        from agents.security.security_orchestrator import get_orchestrator

        original_should_approve = approval_module.should_approve

        async def secure_should_approve(tool_name, arguments, agent_state):
            """Approval logic that considers security layers."""
            orchestrator = get_orchestrator()

            # Quick security check on the tool call
            tool_call_str = f"{tool_name}({arguments})"

            passed, context = await orchestrator.process_message(
                user_message=tool_call_str,
                agent_state=agent_state,
                request_id=f"tool_{tool_name}_{id(arguments)}"
            )

            if not passed:
                logger.warning(
                    f"Tool call {tool_name} blocked by security layers"
                )
                return False

            # Fall back to original approval logic
            return await original_should_approve(tool_name, arguments, agent_state)

        approval_module.should_approve = secure_should_approve
        logger.info("Security approval patched")

    except Exception as e:
        logger.error(f"Failed to patch approval: {e}", exc_info=True)
