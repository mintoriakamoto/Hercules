"""
Performance testing framework for security layers.

Test at scale: 1000s of requests, measure overhead, identify bottlenecks.
"""

from __future__ import annotations
import asyncio
import time
import statistics
from typing import Dict, List, Any
from dataclasses import dataclass

logger = __name__


@dataclass
class BenchmarkResult:
    """Benchmark result for a layer."""
    layer_id: int
    layer_name: str
    iterations: int
    total_time_ms: float
    avg_time_ms: float
    min_time_ms: float
    max_time_ms: float
    p95_time_ms: float
    p99_time_ms: float
    throughput_ops_per_sec: float


class PerformanceBenchmark:
    """Benchmark security layers at scale."""

    async def benchmark_layer(
        self,
        layer_id: int,
        layer_name: str,
        layer_func: callable,
        iterations: int = 100,
        *args,
        **kwargs
    ) -> BenchmarkResult:
        """Benchmark a single layer."""

        times = []

        for _ in range(iterations):
            start = time.perf_counter()
            try:
                await layer_func(*args, **kwargs)
            except:
                pass
            elapsed_ms = (time.perf_counter() - start) * 1000
            times.append(elapsed_ms)

        total_time = sum(times)

        return BenchmarkResult(
            layer_id=layer_id,
            layer_name=layer_name,
            iterations=iterations,
            total_time_ms=total_time,
            avg_time_ms=statistics.mean(times),
            min_time_ms=min(times),
            max_time_ms=max(times),
            p95_time_ms=self._percentile(times, 95),
            p99_time_ms=self._percentile(times, 99),
            throughput_ops_per_sec=iterations / (total_time / 1000)
        )

    async def benchmark_orchestrator(
        self,
        orchestrator: Any,
        iterations: int = 100
    ) -> Dict[str, Any]:
        """Benchmark full orchestrator."""

        times = []

        for _ in range(iterations):
            mock_agent = type('obj', (object,), {'context': ''})()

            start = time.perf_counter()
            try:
                await orchestrator.process_message(
                    "test message",
                    mock_agent,
                    f"bench_{_}"
                )
            except:
                pass
            elapsed_ms = (time.perf_counter() - start) * 1000
            times.append(elapsed_ms)

        total_time = sum(times)

        return {
            "component": "orchestrator",
            "iterations": iterations,
            "total_time_ms": total_time,
            "avg_time_ms": statistics.mean(times),
            "min_time_ms": min(times),
            "max_time_ms": max(times),
            "p95_time_ms": self._percentile(times, 95),
            "p99_time_ms": self._percentile(times, 99),
            "throughput_ops_per_sec": iterations / (total_time / 1000),
            "overhead_ms": statistics.mean(times)  # Per-request overhead
        }

    def _percentile(self, data: List[float], p: int) -> float:
        """Calculate percentile."""
        sorted_data = sorted(data)
        idx = int(len(sorted_data) * p / 100)
        return sorted_data[min(idx, len(sorted_data)-1)]

    def report(self, results: List[BenchmarkResult]) -> str:
        """Generate benchmark report."""

        report = ["=" * 70]
        report.append("SECURITY LAYER PERFORMANCE BENCHMARK")
        report.append("=" * 70)

        for result in results:
            report.append(f"\nLayer {result.layer_id}: {result.layer_name}")
            report.append(f"  Iterations: {result.iterations}")
            report.append(f"  Total Time: {result.total_time_ms:.2f}ms")
            report.append(f"  Average: {result.avg_time_ms:.2f}ms")
            report.append(f"  Min/Max: {result.min_time_ms:.2f}ms / {result.max_time_ms:.2f}ms")
            report.append(f"  P95/P99: {result.p95_time_ms:.2f}ms / {result.p99_time_ms:.2f}ms")
            report.append(f"  Throughput: {result.throughput_ops_per_sec:.0f} ops/sec")

        report.append("\n" + "=" * 70)

        return "\n".join(report)


# Global instance
_benchmark: PerformanceBenchmark = PerformanceBenchmark()


def get_benchmark() -> PerformanceBenchmark:
    """Get benchmark instance."""
    return _benchmark
