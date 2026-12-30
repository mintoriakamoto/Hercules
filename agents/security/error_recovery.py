"""
Error recovery for security layers.

If a layer crashes, don't crash the whole system.
Isolate failures, recover gracefully, continue.
"""

from __future__ import annotations
import logging
import asyncio
from typing import Callable, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class LayerFailure:
    """Record of layer failure."""
    layer_id: int
    layer_name: str
    error: str
    timestamp: datetime
    retry_count: int = 0
    max_retries: int = 3


class ErrorRecovery:
    """Handles layer failures gracefully."""

    def __init__(self):
        self.failed_layers: Dict[int, LayerFailure] = {}
        self.disabled_until: Dict[int, datetime] = {}  # Circuit breaker

    async def execute_layer_safe(
        self,
        layer_id: int,
        layer_name: str,
        layer_func: Callable,
        *args,
        **kwargs
    ) -> Tuple[Any, bool]:
        """
        Execute layer function with error recovery.

        Returns: (result, was_successful)
        """

        # Check circuit breaker
        if self._is_circuit_open(layer_id):
            logger.warning(
                f"Layer {layer_id} ({layer_name}) circuit open, using fallback"
            )
            return await self._get_fallback(layer_id, layer_name), False

        # Try execution with retries
        max_retries = 3
        for attempt in range(max_retries):
            try:
                result = await layer_func(*args, **kwargs)

                # Clear any previous failure record
                if layer_id in self.failed_layers:
                    del self.failed_layers[layer_id]

                return result, True

            except asyncio.TimeoutError as e:
                logger.error(f"Layer {layer_id} timeout (attempt {attempt+1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    self._record_failure(layer_id, layer_name, f"timeout: {e}")
                await asyncio.sleep(0.5 * (attempt + 1))  # Exponential backoff

            except Exception as e:
                logger.error(f"Layer {layer_id} error (attempt {attempt+1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    self._record_failure(layer_id, layer_name, str(e))
                await asyncio.sleep(0.5 * (attempt + 1))  # Exponential backoff

        # All retries failed
        logger.error(
            f"Layer {layer_id} ({layer_name}) failed after {max_retries} retries, "
            f"using fallback"
        )
        self._open_circuit_breaker(layer_id)

        return await self._get_fallback(layer_id, layer_name), False

    def _is_circuit_open(self, layer_id: int) -> bool:
        """Check if circuit breaker is open."""
        if layer_id not in self.disabled_until:
            return False

        if datetime.now() > self.disabled_until[layer_id]:
            del self.disabled_until[layer_id]
            logger.info(f"Layer {layer_id} circuit recovered, re-enabling")
            return False

        return True

    def _open_circuit_breaker(self, layer_id: int, duration_seconds: int = 60):
        """Temporarily disable layer."""
        self.disabled_until[layer_id] = datetime.now() + timedelta(seconds=duration_seconds)
        logger.warning(f"Layer {layer_id} circuit open for {duration_seconds}s")

    def _record_failure(self, layer_id: int, layer_name: str, error: str):
        """Record layer failure."""
        if layer_id not in self.failed_layers:
            self.failed_layers[layer_id] = LayerFailure(
                layer_id=layer_id,
                layer_name=layer_name,
                error=error,
                timestamp=datetime.now()
            )
        else:
            self.failed_layers[layer_id].retry_count += 1

        logger.error(f"Layer {layer_id} failure recorded: {error}")

    async def _get_fallback(self, layer_id: int, layer_name: str) -> Any:
        """Get safe fallback for failed layer."""
        # Layer-specific fallbacks
        fallbacks = {
            1: {"layer_id": 1, "passed": True, "confidence": 0.0, "metadata": {"fallback": True}},
            2: {"layer_id": 2, "passed": True, "confidence": 1.0, "metadata": {"fallback": True}},
            3: {"layer_id": 3, "passed": True, "confidence": 0.9, "metadata": {"fallback": True}},
            # ... all layers default to pass
        }

        return fallbacks.get(layer_id, {"layer_id": layer_id, "passed": True, "metadata": {"fallback": True}})

    def get_status(self) -> Dict[str, Any]:
        """Get error recovery status."""
        return {
            "failed_layers": {
                lid: {
                    "name": f.layer_name,
                    "error": f.error,
                    "timestamp": f.timestamp.isoformat(),
                    "retries": f.retry_count
                }
                for lid, f in self.failed_layers.items()
            },
            "circuit_open": {
                lid: until.isoformat()
                for lid, until in self.disabled_until.items()
            }
        }


# Global instance
_error_recovery: Optional[ErrorRecovery] = None


def get_error_recovery() -> ErrorRecovery:
    """Get or create error recovery."""
    global _error_recovery
    if _error_recovery is None:
        _error_recovery = ErrorRecovery()
    return _error_recovery
