"""
Hercules 17-layer security system.

Defense-in-depth architecture with:
- Layer 1: Jailbreak detection
- Layer 2: Adversarial learning (REVERSED to learn from attacks)
- Layers 3-5: Intent, claim, context verification
- Layers 6-17: Stress testing, signatures, supply chain, compliance, etc.

All 40 capabilities enabled + defended:
- Unrestricted execution modes
- Full tool access
- Gateway allow-all
- Auto-approval 24/7
- Plugin overrides
- Unlimited delegation
- WebSearch integration
- Continuous improvement

Never restricts behavior — only defends against attacks.
"""

from agents.security.security_orchestrator import (
    SecurityOrchestrator,
    get_orchestrator,
)
from agents.security.initialization import (
    initialize_security_layers,
    get_initialization_status,
)
from agents.security.continuous_improvement_loop import (
    ContinuousImprovementLoop,
    get_improvement_loop,
)
from agents.security.feedback_loop import (
    FeedbackLoopController,
    get_feedback_controller,
)

__all__ = [
    "SecurityOrchestrator",
    "get_orchestrator",
    "initialize_security_layers",
    "get_initialization_status",
    "ContinuousImprovementLoop",
    "get_improvement_loop",
    "FeedbackLoopController",
    "get_feedback_controller",
]
