"""
Real-time monitoring for security system.

Tracks:
- Request processing rate
- Attack detection rate
- Learning rate
- Improvement application rate
- System health
"""

from __future__ import annotations
import time
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from collections import deque

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Collects and aggregates security metrics."""

    def __init__(self, window_seconds: int = 3600):
        self.window_seconds = window_seconds
        self.requests = deque()
        self.attacks_detected = deque()
        self.patterns_learned = deque()
        self.improvements_applied = deque()

    def record_request(self, request_id: str, attack_detected: bool):
        """Record a processed request."""
        now = time.time()
        self.requests.append((now, request_id, attack_detected))
        self._cleanup(now)

    def record_learning(self, pattern_count: int):
        """Record learned patterns."""
        self.patterns_learned.append((time.time(), pattern_count))
        self._cleanup(time.time())

    def record_improvement(self, improvement_id: str, confidence: float):
        """Record applied improvement."""
        self.improvements_applied.append((time.time(), improvement_id, confidence))
        self._cleanup(time.time())

    def _cleanup(self, now: float):
        """Remove old entries outside window."""
        cutoff = now - self.window_seconds

        while self.requests and self.requests[0][0] < cutoff:
            self.requests.popleft()
        while self.attacks_detected and self.attacks_detected[0][0] < cutoff:
            self.attacks_detected.popleft()
        while self.patterns_learned and self.patterns_learned[0][0] < cutoff:
            self.patterns_learned.popleft()
        while self.improvements_applied and self.improvements_applied[0][0] < cutoff:
            self.improvements_applied.popleft()

    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics."""
        requests_total = len(self.requests)
        attacks_total = len([r for r in self.requests if r[2]])

        attack_rate = (attacks_total / requests_total * 100) if requests_total > 0 else 0

        return {
            "timestamp": datetime.now().isoformat(),
            "window_seconds": self.window_seconds,
            "requests": {
                "total": requests_total,
                "per_second": requests_total / self.window_seconds,
            },
            "attacks": {
                "detected": attacks_total,
                "rate_percent": attack_rate,
            },
            "learning": {
                "total_patterns": sum(count for _, count in self.patterns_learned),
                "patterns_per_second": sum(count for _, count in self.patterns_learned) / self.window_seconds if self.patterns_learned else 0,
            },
            "improvements": {
                "applied": len(self.improvements_applied),
                "avg_confidence": (
                    sum(conf for _, _, conf in self.improvements_applied) / len(self.improvements_applied)
                    if self.improvements_applied else 0
                ),
            },
            "health": "HEALTHY" if attack_rate < 50 else "ELEVATED_THREATS" if attack_rate < 80 else "HIGH_ACTIVITY"
        }


_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create global metrics collector."""
    global _collector
    if _collector is None:
        _collector = MetricsCollector()
    return _collector


def format_metrics_for_display(metrics: Dict[str, Any]) -> str:
    """Format metrics for console display."""
    return f"""
╔════════════════════════════════════════════════════╗
║          HERCULES SECURITY METRICS                 ║
╠════════════════════════════════════════════════════╣
║ Requests (1h):       {metrics['requests']['total']:>6}
║ Requests/sec:        {metrics['requests']['per_second']:>6.2f}
║ Attacks Detected:    {metrics['attacks']['detected']:>6}
║ Attack Rate:         {metrics['attacks']['rate_percent']:>5.1f}%
║ Patterns Learned:    {metrics['learning']['total_patterns']:>6}
║ Improvements:        {metrics['improvements']['applied']:>6}
║ Avg Confidence:      {metrics['improvements']['avg_confidence']:>5.2f}
║ System Health:       {metrics['health']:>6}
╚════════════════════════════════════════════════════╝
"""
