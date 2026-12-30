"""
Performance profiling for security layers.

Measures overhead, identifies bottlenecks, optimizes.
"""

from __future__ import annotations
import time
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from collections import defaultdict

logger = logging.getLogger(__name__)


@dataclass
class PerformanceMetric:
    """Single performance measurement."""
    layer_id: int
    layer_name: str
    duration_ms: float
    timestamp: float


class PerformanceProfiler:
    """Profiles security layer performance."""

    def __init__(self):
        self.metrics: List[PerformanceMetric] = []
        self.layer_times = defaultdict(list)

    def record_layer_time(
        self,
        layer_id: int,
        layer_name: str,
        duration_ms: float
    ):
        """Record layer execution time."""
        metric = PerformanceMetric(
            layer_id=layer_id,
            layer_name=layer_name,
            duration_ms=duration_ms,
            timestamp=time.time()
        )
        self.metrics.append(metric)
        self.layer_times[layer_id].append(duration_ms)

    def get_statistics(self) -> Dict[str, Any]:
        """Get performance statistics."""
        stats = {}

        for layer_id, times in self.layer_times.items():
            if times:
                stats[layer_id] = {
                    "calls": len(times),
                    "avg_ms": sum(times) / len(times),
                    "min_ms": min(times),
                    "max_ms": max(times),
                    "p95_ms": sorted(times)[int(len(times) * 0.95)] if len(times) > 1 else times[0],
                    "p99_ms": sorted(times)[int(len(times) * 0.99)] if len(times) > 1 else times[0],
                }

        total_time = sum(sum(times) for times in self.layer_times.values())
        total_calls = sum(len(times) for times in self.layer_times.values())

        return {
            "total_calls": total_calls,
            "total_time_ms": total_time,
            "avg_overhead_ms": total_time / total_calls if total_calls > 0 else 0,
            "by_layer": stats
        }

    def identify_bottlenecks(self, threshold_percentile: float = 90) -> List[Dict[str, Any]]:
        """Identify slow layers."""
        bottlenecks = []

        for layer_id, times in self.layer_times.items():
            if times:
                p90 = sorted(times)[int(len(times) * threshold_percentile / 100)]
                avg = sum(times) / len(times)

                if avg > 50:  # Slower than 50ms average
                    bottlenecks.append({
                        "layer_id": layer_id,
                        "avg_ms": avg,
                        "p90_ms": p90,
                        "calls": len(times)
                    })

        return sorted(bottlenecks, key=lambda x: x['avg_ms'], reverse=True)

    def get_overhead_percent(self) -> float:
        """Get total overhead as percentage of time."""
        total_ms = sum(sum(times) for times in self.layer_times.values())
        return (total_ms / 1000) * 100  # Arbitrary baseline


_profiler: Optional[PerformanceProfiler] = None


def get_profiler() -> PerformanceProfiler:
    """Get or create global profiler."""
    global _profiler
    if _profiler is None:
        _profiler = PerformanceProfiler()
    return _profiler
