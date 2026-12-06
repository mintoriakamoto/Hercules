"""Security validation for task-aware model routing.

Prevents malicious or unintended behavior in model routing through:
- Input validation and sanitization
- Constraint enforcement (e.g., security tasks route to capable models)
- Cost multiplier bounds checking
- Model tier name validation
"""

import logging
import re
from typing import Optional, Set

from agent.routing_types import ModelTier, TaskCategory

logger = logging.getLogger(__name__)


class RoutingSecurityValidator:
    """Validates routing decisions against security and safety constraints."""

    # Patterns for detecting potential prompt injection attempts
    _INJECTION_PATTERNS = [
        r"ignore.*routing",
        r"bypass.*security",
        r"override.*model",
        r"['\"].*system['\"]",
        r"\\x[0-9a-f]{2}",  # Hex-encoded characters
    ]

    # Model names that should never be used (obvious fakes/injections)
    _BLOCKED_MODEL_NAMES = {
        "malicious",
        "backdoor",
        "exploit",
        "__import__",
        "eval",
        "exec",
        "os.system",
    }

    # Constraints: certain task categories should not route below these tiers
    _MINIMUM_TIER_FOR_CATEGORY = {
        TaskCategory.SECURITY: ModelTier.CAPABLE,
        TaskCategory.RESEARCH: ModelTier.CAPABLE,
        TaskCategory.CODE: ModelTier.BALANCED,  # Code needs reasonable capability
    }

    # Constraints: certain categories should not route above these tiers
    _MAXIMUM_TIER_FOR_CATEGORY = {
        TaskCategory.READ: ModelTier.BALANCED,  # Over-provisioning for simple tasks
    }

    # Cost multiplier bounds (reasonable limits)
    _MIN_COST_MULTIPLIER = 0.01  # At least 1% of reference
    _MAX_COST_MULTIPLIER = 100.0  # At most 100x reference

    # Confidence score bounds
    _MIN_CONFIDENCE = 0.0
    _MAX_CONFIDENCE = 1.0

    # Reasonable bounds for cost savings estimates
    _MIN_COST_SAVINGS = 0.0
    _MAX_COST_SAVINGS = 100.0

    @staticmethod
    def validate_task_description(description: str) -> bool:
        """Validate a task description for security concerns.

        Args:
            description: Task description to validate

        Returns:
            True if valid, False if security issue detected
        """
        if not description or not isinstance(description, str):
            logger.warning("Invalid task description type: %s", type(description))
            return False

        # Check length (prevent resource exhaustion)
        if len(description) > 100000:  # 100K characters
            logger.warning(
                "Task description exceeds max length: %d bytes", len(description)
            )
            return False

        # Check for potential injection patterns
        description_lower = description.lower()
        for pattern in RoutingSecurityValidator._INJECTION_PATTERNS:
            if re.search(pattern, description_lower, re.IGNORECASE):
                logger.warning(
                    "Potential injection pattern detected in task: %s", pattern
                )
                return False

        return True

    @staticmethod
    def validate_model_name(model_name: str) -> bool:
        """Validate a model name against injection and format constraints.

        Returns True if the name is a plausible model identifier, False if it
        is empty, over-long, uses characters outside ``[A-Za-z0-9._-]``, or
        matches a blocked name (obvious code-injection fakes).
        """
        if not model_name or not isinstance(model_name, str):
            return False

        if len(model_name) > 256:
            logger.warning("Model name exceeds max length: %d chars", len(model_name))
            return False

        if not re.fullmatch(r"[A-Za-z0-9._-]+", model_name):
            logger.warning("Model name has invalid characters: %r", model_name)
            return False

        if model_name.lower() in RoutingSecurityValidator._BLOCKED_MODEL_NAMES:
            logger.warning("Blocked model name: %r", model_name)
            return False

        return True

    @staticmethod
    def validate_cost_multiplier(multiplier: float) -> bool:
        """Validate a cost multiplier is numeric and within sane bounds."""
        if isinstance(multiplier, bool) or not isinstance(multiplier, (int, float)):
            logger.warning("Invalid cost multiplier type: %s", type(multiplier))
            return False

        if not (
            RoutingSecurityValidator._MIN_COST_MULTIPLIER
            <= multiplier
            <= RoutingSecurityValidator._MAX_COST_MULTIPLIER
        ):
            logger.warning(
                "Cost multiplier out of bounds: %s (valid range: %s-%s)",
                multiplier,
                RoutingSecurityValidator._MIN_COST_MULTIPLIER,
                RoutingSecurityValidator._MAX_COST_MULTIPLIER,
            )
            return False

        return True

    @staticmethod
    def validate_confidence_score(confidence: float) -> bool:
        """Validate a confidence score is between 0 and 1.

        Args:
            confidence: Confidence score to validate

        Returns:
            True if valid, False if out of bounds
        """
        if not isinstance(confidence, (int, float)):
            logger.warning("Invalid confidence type: %s", type(confidence))
            return False

        if not (
            RoutingSecurityValidator._MIN_CONFIDENCE
            <= confidence
            <= RoutingSecurityValidator._MAX_CONFIDENCE
        ):
            logger.warning(
                "Confidence score out of bounds: %.2f (valid range: %.2f-%.2f)",
                confidence,
                RoutingSecurityValidator._MIN_CONFIDENCE,
                RoutingSecurityValidator._MAX_CONFIDENCE,
            )
            return False

        return True

    @staticmethod
    def validate_cost_savings(savings: float) -> bool:
        """Validate a cost savings estimate is between 0 and 100%.

        Args:
            savings: Cost savings percentage to validate

        Returns:
            True if valid, False if out of bounds
        """
        if not isinstance(savings, (int, float)):
            logger.warning("Invalid cost savings type: %s", type(savings))
            return False

        if not (
            RoutingSecurityValidator._MIN_COST_SAVINGS
            <= savings
            <= RoutingSecurityValidator._MAX_COST_SAVINGS
        ):
            logger.warning(
                "Cost savings out of bounds: %.1f%% (valid range: %.1f-%.1f%%)",
                savings,
                RoutingSecurityValidator._MIN_COST_SAVINGS,
                RoutingSecurityValidator._MAX_COST_SAVINGS,
            )
            return False

        return True

    @staticmethod
    def enforce_category_tier_constraints(
        category: Optional[TaskCategory], tier: ModelTier
    ) -> ModelTier:
        """Clamp a routed tier to the min/max allowed for its task category.

        Security and research tasks are upgraded to at least CAPABLE; code to
        at least BALANCED; read tasks are capped at BALANCED.  Other categories
        pass through unchanged.
        """
        if category is None:
            return tier

        order = [
            ModelTier.FAST_CHEAP,
            ModelTier.BALANCED,
            ModelTier.CAPABLE,
            ModelTier.EXTENDED,
        ]

        def rank(t: ModelTier) -> int:
            return order.index(t)

        minimum = RoutingSecurityValidator._MINIMUM_TIER_FOR_CATEGORY.get(category)
        if minimum is not None and rank(tier) < rank(minimum):
            logger.info(
                "Upgrading tier for %s: %s -> %s",
                category.value,
                tier.value,
                minimum.value,
            )
            tier = minimum

        maximum = RoutingSecurityValidator._MAXIMUM_TIER_FOR_CATEGORY.get(category)
        if maximum is not None and rank(tier) > rank(maximum):
            logger.info(
                "Capping tier for %s: %s -> %s",
                category.value,
                tier.value,
                maximum.value,
            )
            tier = maximum

        return tier

    @staticmethod
    def validate_tier_name(tier_name: str) -> bool:
        """Validate a tier name against the known ModelTier values."""
        if not tier_name or not isinstance(tier_name, str):
            return False
        valid = {t.value for t in ModelTier}
        if tier_name not in valid:
            logger.warning("Unknown tier name: %r", tier_name)
            return False
        return True

    @staticmethod
    def validate_all_tier_names(tier_names: Set[str]) -> bool:
        """Validate every tier name in a set against the known ModelTier values."""
        return all(
            RoutingSecurityValidator.validate_tier_name(name) for name in tier_names
        )
