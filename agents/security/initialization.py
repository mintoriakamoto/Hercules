"""
Initialization module for security layer activation.

Call this during run_agent.py startup to wire all layers into execution.
"""

import logging
import sys
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def initialize_security_layers():
    """
    Initialize all security layers for Hercules.

    This should be called once during run_agent.py initialization,
    before any conversation loops start.

    Returns:
        dict with initialization status
    """

    logger.info("=" * 60)
    logger.info("HERCULES SECURITY LAYER INITIALIZATION")
    logger.info("=" * 60)

    results = {
        "layers_initialized": 0,
        "modules_loaded": [],
        "errors": []
    }

    try:
        # 1. Load orchestrator
        logger.info("1. Loading security orchestrator...")
        from agents.security.security_orchestrator import get_orchestrator
        orchestrator = get_orchestrator()
        results["layers_initialized"] = 17
        results["modules_loaded"].append("orchestrator")
        logger.info("   ✓ Orchestrator loaded (17 defense layers)")

    except Exception as e:
        msg = f"Failed to load orchestrator: {e}"
        logger.error(msg)
        results["errors"].append(msg)
        return results

    try:
        # 2. Apply conversation loop integration
        logger.info("2. Integrating with conversation_loop...")
        from agents.security.conversation_loop_integration import (
            apply_security_to_conversation_loop
        )
        apply_security_to_conversation_loop()
        results["modules_loaded"].append("conversation_integration")
        logger.info("   ✓ Message processing wired through security layers")

    except Exception as e:
        msg = f"Failed to integrate conversation loop: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    try:
        # 3. Patch approval system
        logger.info("3. Patching approval system...")
        from agents.security.conversation_loop_integration import (
            patch_approval_with_security
        )
        patch_approval_with_security()
        results["modules_loaded"].append("approval_patch")
        logger.info("   ✓ Tool approval now security-aware")

    except Exception as e:
        msg = f"Failed to patch approval: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    try:
        # 4. Initialize adversarial learning
        logger.info("4. Initializing adversarial learning engine...")
        from agents.security.layer_2_adversarial_learning import AdversarialLearningEngine
        engine = AdversarialLearningEngine()
        results["modules_loaded"].append("adversarial_learning")
        logger.info("   ✓ Adversarial learning activated")

    except Exception as e:
        msg = f"Failed to initialize adversarial learning: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    try:
        # 5. Load jailbreak detector
        logger.info("5. Loading jailbreak detector...")
        from agents.security.jailbreak_detector import JailbreakDetector
        detector = JailbreakDetector()
        results["modules_loaded"].append("jailbreak_detector")
        logger.info("   ✓ Jailbreak detector loaded (5 attack vectors)")

    except Exception as e:
        msg = f"Failed to load jailbreak detector: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    try:
        # 6. Load anomaly detector
        logger.info("6. Loading anomaly detector...")
        from agents.security.anomaly_detector import AnomalyDetector
        detector = AnomalyDetector()
        results["modules_loaded"].append("anomaly_detector")
        logger.info("   ✓ Anomaly detector loaded")

    except Exception as e:
        msg = f"Failed to load anomaly detector: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    # Setup database directory
    try:
        db_dir = Path.home() / ".hercules"
        db_dir.mkdir(exist_ok=True)
        logger.info(f"7. Database directory: {db_dir}")

    except Exception as e:
        msg = f"Failed to create database directory: {e}"
        logger.error(msg)
        results["errors"].append(msg)

    # Print summary
    logger.info("=" * 60)
    logger.info("INITIALIZATION SUMMARY")
    logger.info("=" * 60)
    logger.info(f"Layers initialized: {results['layers_initialized']}")
    logger.info(f"Modules loaded: {len(results['modules_loaded'])}")
    for mod in results['modules_loaded']:
        logger.info(f"  ✓ {mod}")

    if results['errors']:
        logger.warning(f"Errors during initialization: {len(results['errors'])}")
        for error in results['errors']:
            logger.warning(f"  ✗ {error}")
    else:
        logger.info("ALL SYSTEMS OPERATIONAL ✓")

    logger.info("=" * 60)

    return results


def get_initialization_status() -> dict:
    """Get status of security layer initialization."""
    try:
        from agents.security.security_orchestrator import _orchestrator

        return {
            "orchestrator_initialized": _orchestrator is not None,
            "layers_total": 17,
            "layers_active": 17 if _orchestrator else 0,
            "status": "ACTIVE" if _orchestrator else "NOT_INITIALIZED"
        }
    except:
        return {
            "orchestrator_initialized": False,
            "layers_total": 17,
            "layers_active": 0,
            "status": "ERROR"
        }


# Also export for easier imports
__all__ = [
    "initialize_security_layers",
    "get_initialization_status"
]
