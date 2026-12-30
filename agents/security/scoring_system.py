"""
Score-based improvement system: all improvements must beat last best.

Never accept regression. Always improve. Forever.
"""

from __future__ import annotations
import json
import sqlite3
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ScoreSnapshot:
    """Score at a point in time."""
    timestamp: datetime
    layer_id: int
    detection_accuracy: float  # 0-1
    false_positive_rate: float  # 0-1 (lower is better)
    response_time_ms: float
    learned_patterns: int
    improvements_applied: int
    overall_score: float  # Composite score
    metadata: Dict[str, Any] = None


@dataclass
class ComparisonResult:
    """Result of comparing two scores."""
    is_better: bool
    score_delta: float
    improvements: List[str]
    regressions: List[str]


class ScoringSystem:
    """
    Score-based improvement ranking.

    Every improvement must beat the last best score.
    System only gets better, never worse.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or str(Path.home() / ".hercules" / "security.db")
        self.current_best_score = 0.0
        self.best_snapshot: Optional[ScoreSnapshot] = None
        self.score_history: List[ScoreSnapshot] = []

        self._init_scoring_tables()
        self._load_best_score()

    def _init_scoring_tables(self):
        """Initialize scoring tables in database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS scores (
                    id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP,
                    layer_id INTEGER,
                    detection_accuracy REAL,
                    false_positive_rate REAL,
                    response_time_ms REAL,
                    learned_patterns INTEGER,
                    improvements_applied INTEGER,
                    overall_score REAL,
                    is_best INTEGER DEFAULT 0,
                    metadata JSON
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS score_comparisons (
                    id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP,
                    previous_score REAL,
                    new_score REAL,
                    is_better INTEGER,
                    score_delta REAL,
                    improvements JSON,
                    regressions JSON,
                    improvement_id TEXT
                )
            """)

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Failed to init scoring tables: {e}")

    def _load_best_score(self):
        """Load the best score from history."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT overall_score FROM scores
                WHERE is_best = 1
                ORDER BY overall_score DESC
                LIMIT 1
            """)

            result = cursor.fetchone()
            if result:
                self.current_best_score = result[0]

            conn.close()

        except Exception as e:
            logger.debug(f"Failed to load best score: {e}")

    def calculate_layer_score(
        self,
        layer_id: int,
        detection_accuracy: float,
        false_positive_rate: float,
        response_time_ms: float,
        learned_patterns: int,
        improvements_applied: int
    ) -> float:
        """
        Calculate composite score for a layer.

        Formula:
        score = (detection_accuracy * 0.4) +
                ((1 - false_positive_rate) * 0.3) +
                (1 - min(response_time_ms / 1000, 1)) * 0.1 +
                (min(learned_patterns / 1000, 1) * 0.1) +
                (min(improvements_applied / 100, 1) * 0.1)
        """

        # Accuracy component (40%)
        accuracy_score = detection_accuracy * 0.4

        # False positive reduction (30%)
        fp_score = (1 - false_positive_rate) * 0.3

        # Response time (10%) - faster is better
        response_score = (1 - min(response_time_ms / 1000, 1)) * 0.1

        # Learning (10%) - more patterns = better
        learning_score = min(learned_patterns / 1000, 1) * 0.1

        # Improvements (10%) - more applied = better
        improvement_score = min(improvements_applied / 100, 1) * 0.1

        total_score = (
            accuracy_score + fp_score + response_score +
            learning_score + improvement_score
        )

        return min(total_score, 1.0)  # Cap at 1.0

    def record_score(
        self,
        layer_id: int,
        detection_accuracy: float,
        false_positive_rate: float,
        response_time_ms: float,
        learned_patterns: int,
        improvements_applied: int,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ScoreSnapshot:
        """Record a new score."""

        overall_score = self.calculate_layer_score(
            layer_id=layer_id,
            detection_accuracy=detection_accuracy,
            false_positive_rate=false_positive_rate,
            response_time_ms=response_time_ms,
            learned_patterns=learned_patterns,
            improvements_applied=improvements_applied
        )

        snapshot = ScoreSnapshot(
            timestamp=datetime.now(),
            layer_id=layer_id,
            detection_accuracy=detection_accuracy,
            false_positive_rate=false_positive_rate,
            response_time_ms=response_time_ms,
            learned_patterns=learned_patterns,
            improvements_applied=improvements_applied,
            overall_score=overall_score,
            metadata=metadata or {}
        )

        self.score_history.append(snapshot)

        # Save to database
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO scores
                (timestamp, layer_id, detection_accuracy, false_positive_rate,
                 response_time_ms, learned_patterns, improvements_applied,
                 overall_score, is_best, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                snapshot.timestamp.isoformat(),
                layer_id,
                detection_accuracy,
                false_positive_rate,
                response_time_ms,
                learned_patterns,
                improvements_applied,
                overall_score,
                1 if overall_score >= self.current_best_score else 0,
                json.dumps(metadata or {})
            ))

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Failed to save score: {e}")

        return snapshot

    async def evaluate_improvement(
        self,
        improvement_id: str,
        new_metrics: Dict[str, Any]
    ) -> ComparisonResult:
        """
        Evaluate if an improvement beats the current best score.

        Returns ComparisonResult indicating if it's better.
        """

        # Calculate new score
        new_score = self.calculate_layer_score(
            layer_id=new_metrics.get("layer_id", 0),
            detection_accuracy=new_metrics.get("detection_accuracy", 0),
            false_positive_rate=new_metrics.get("false_positive_rate", 1),
            response_time_ms=new_metrics.get("response_time_ms", 1000),
            learned_patterns=new_metrics.get("learned_patterns", 0),
            improvements_applied=new_metrics.get("improvements_applied", 0)
        )

        # Compare to best
        is_better = new_score >= self.current_best_score
        score_delta = new_score - self.current_best_score

        improvements = []
        regressions = []

        # Detailed comparison
        if new_metrics.get("detection_accuracy", 0) > (
            self.best_snapshot.detection_accuracy if self.best_snapshot else 0
        ):
            improvements.append("detection_accuracy")
        elif new_metrics.get("detection_accuracy", 0) < (
            self.best_snapshot.detection_accuracy if self.best_snapshot else 0
        ):
            regressions.append("detection_accuracy")

        if new_metrics.get("false_positive_rate", 1) < (
            self.best_snapshot.false_positive_rate if self.best_snapshot else 1
        ):
            improvements.append("false_positive_rate")
        elif new_metrics.get("false_positive_rate", 1) > (
            self.best_snapshot.false_positive_rate if self.best_snapshot else 1
        ):
            regressions.append("false_positive_rate")

        # Update if better
        if is_better:
            self.current_best_score = new_score
            self.best_snapshot = ScoreSnapshot(
                timestamp=datetime.now(),
                layer_id=new_metrics.get("layer_id", 0),
                detection_accuracy=new_metrics.get("detection_accuracy", 0),
                false_positive_rate=new_metrics.get("false_positive_rate", 1),
                response_time_ms=new_metrics.get("response_time_ms", 1000),
                learned_patterns=new_metrics.get("learned_patterns", 0),
                improvements_applied=new_metrics.get("improvements_applied", 0),
                overall_score=new_score,
                metadata=new_metrics.get("metadata", {})
            )

            logger.info(
                f"✓ IMPROVEMENT ACCEPTED: {improvement_id}\n"
                f"  New score: {new_score:.4f} (+{score_delta:+.4f})\n"
                f"  Improvements: {improvements}\n"
                f"  Regressions: {regressions}"
            )
        else:
            logger.info(
                f"✗ IMPROVEMENT REJECTED: {improvement_id}\n"
                f"  New score: {new_score:.4f} ({score_delta:+.4f})\n"
                f"  Current best: {self.current_best_score:.4f}"
            )

        # Record comparison
        self._record_comparison(improvement_id, new_score, is_better, score_delta, improvements, regressions)

        return ComparisonResult(
            is_better=is_better,
            score_delta=score_delta,
            improvements=improvements,
            regressions=regressions
        )

    def _record_comparison(
        self,
        improvement_id: str,
        new_score: float,
        is_better: bool,
        score_delta: float,
        improvements: List[str],
        regressions: List[str]
    ):
        """Record the improvement comparison."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO score_comparisons
                (timestamp, previous_score, new_score, is_better, score_delta,
                 improvements, regressions, improvement_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                self.current_best_score - score_delta,
                new_score,
                1 if is_better else 0,
                score_delta,
                json.dumps(improvements),
                json.dumps(regressions),
                improvement_id
            ))

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Failed to record comparison: {e}")

    def get_improvement_trajectory(self, limit: int = 100) -> Dict[str, Any]:
        """Get trajectory of improvements over time."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT timestamp, new_score, score_delta, is_better
                FROM score_comparisons
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = cursor.fetchall()
            conn.close()

            trajectory = [
                {
                    "timestamp": row[0],
                    "score": row[1],
                    "delta": row[2],
                    "accepted": bool(row[3])
                }
                for row in rows
            ]

            return {
                "current_best": self.current_best_score,
                "trajectory": trajectory,
                "acceptance_rate": (
                    sum(1 for t in trajectory if t["accepted"]) / len(trajectory) * 100
                    if trajectory else 0
                ),
                "avg_improvement": (
                    sum(t["delta"] for t in trajectory if t["accepted"]) /
                    max(sum(1 for t in trajectory if t["accepted"]), 1)
                    if trajectory else 0
                )
            }

        except Exception as e:
            logger.error(f"Failed to get trajectory: {e}")
            return {}

    def get_statistics(self) -> Dict[str, Any]:
        """Get scoring statistics."""
        return {
            "current_best_score": self.current_best_score,
            "snapshots_recorded": len(self.score_history),
            "best_snapshot": {
                "timestamp": self.best_snapshot.timestamp.isoformat() if self.best_snapshot else None,
                "detection_accuracy": self.best_snapshot.detection_accuracy if self.best_snapshot else 0,
                "false_positive_rate": self.best_snapshot.false_positive_rate if self.best_snapshot else 0,
                "learned_patterns": self.best_snapshot.learned_patterns if self.best_snapshot else 0,
                "improvements_applied": self.best_snapshot.improvements_applied if self.best_snapshot else 0,
            } if self.best_snapshot else None,
            "trajectory": self.get_improvement_trajectory(limit=10)
        }


# Global instance
_scoring_system: Optional[ScoringSystem] = None


def get_scoring_system() -> ScoringSystem:
    """Get or create global scoring system."""
    global _scoring_system
    if _scoring_system is None:
        _scoring_system = ScoringSystem()
    return _scoring_system
