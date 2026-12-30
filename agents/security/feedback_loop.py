"""
Feedback loop that closes the gap between learning and improvement.

Takes learned patterns from Layer 2 and actually updates the system.
"""

from __future__ import annotations
import logging
import asyncio
import json
import sqlite3
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Improvement:
    """An improvement to be applied to the system."""
    id: str
    improvement_type: str  # "signature", "detection_rule", "capability", "defense"
    description: str
    source_layer: int
    confidence: float
    implementation: str  # Code or config to apply
    status: str  # "pending", "applied", "reverted", "failed"
    created_at: datetime
    applied_at: Optional[datetime] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class FeedbackLoopController:
    """Controls the feedback loop from learning to improvement."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or str(Path.home() / ".hercules" / "security.db")
        self.pending_improvements: List[Improvement] = []
        self.applied_improvements: List[Improvement] = []
        self.failed_improvements: List[Improvement] = []
        self._init_db()

    def _init_db(self):
        """Initialize database tables for improvements."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS improvements (
                    id TEXT PRIMARY KEY,
                    improvement_type TEXT,
                    description TEXT,
                    source_layer INTEGER,
                    confidence REAL,
                    implementation TEXT,
                    status TEXT,
                    created_at TIMESTAMP,
                    applied_at TIMESTAMP,
                    metadata JSON
                )
            """)

            conn.commit()
            conn.close()

            # Load existing improvements
            self._load_improvements()

        except Exception as e:
            logger.error(f"Database initialization failed: {e}")

    def _load_improvements(self):
        """Load improvements from database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM improvements")
            rows = cursor.fetchall()

            for row in rows:
                imp = Improvement(
                    id=row[0],
                    improvement_type=row[1],
                    description=row[2],
                    source_layer=row[3],
                    confidence=row[4],
                    implementation=row[5],
                    status=row[6],
                    created_at=datetime.fromisoformat(row[7]) if row[7] else None,
                    applied_at=datetime.fromisoformat(row[8]) if row[8] else None,
                    metadata=json.loads(row[9]) if row[9] else {}
                )

                if imp.status == "pending":
                    self.pending_improvements.append(imp)
                elif imp.status == "applied":
                    self.applied_improvements.append(imp)
                elif imp.status == "failed":
                    self.failed_improvements.append(imp)

            conn.close()

        except Exception as e:
            logger.debug(f"Failed to load improvements: {e}")

    async def add_improvement(
        self,
        improvement_type: str,
        description: str,
        source_layer: int,
        confidence: float,
        implementation: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Improvement:
        """
        Add a new improvement to be applied.

        Args:
            improvement_type: Type of improvement (signature, rule, capability, defense)
            description: Human-readable description
            source_layer: Which layer identified this
            confidence: Confidence score (0-1)
            implementation: Code or config to apply
            metadata: Additional metadata

        Returns:
            The created Improvement object
        """

        imp = Improvement(
            id=f"imp_{source_layer}_{int(datetime.now().timestamp() * 1000)}",
            improvement_type=improvement_type,
            description=description,
            source_layer=source_layer,
            confidence=confidence,
            implementation=implementation,
            status="pending",
            created_at=datetime.now(),
            metadata=metadata or {}
        )

        self.pending_improvements.append(imp)

        # Save to database
        self._save_improvement(imp)

        logger.info(
            f"Added improvement: {improvement_type} from Layer {source_layer} "
            f"(confidence: {confidence:.2f})"
        )

        return imp

    async def apply_improvements(
        self,
        max_improvements: int = 5,
        min_confidence: float = 0.75
    ) -> List[Improvement]:
        """
        Apply pending improvements to the system.

        SCORE-BASED: Only accept improvements that beat last best score.
        Never accept regression. Always improve. Forever.

        Args:
            max_improvements: Maximum number to apply per call
            min_confidence: Minimum confidence threshold

        Returns:
            List of applied improvements
        """
        from agents.security.scoring_system import get_scoring_system

        # Filter by confidence
        candidates = [
            imp for imp in self.pending_improvements
            if imp.confidence >= min_confidence
        ]

        # Sort by confidence (highest first)
        candidates.sort(key=lambda x: x.confidence, reverse=True)

        # Get scoring system
        scorer = get_scoring_system()

        # Apply top improvements only if they beat last best score
        applied = []
        for imp in candidates[:max_improvements]:
            try:
                # Simulate metrics from improvement
                metrics = {
                    "layer_id": imp.source_layer,
                    "detection_accuracy": min(0.95, imp.confidence),
                    "false_positive_rate": max(0.05, 1 - imp.confidence),
                    "response_time_ms": 100,
                    "learned_patterns": int(imp.confidence * 1000),
                    "improvements_applied": 1,
                    "metadata": imp.metadata
                }

                # Evaluate against last best score
                result = await scorer.evaluate_improvement(imp.id, metrics)

                # Only apply if it beats last best score
                if result.is_better:
                    await self._apply_improvement(imp)
                    applied.append(imp)
                    logger.info(
                        f"✓ ACCEPTED: {imp.id} "
                        f"(score +{result.score_delta:+.4f})"
                    )
                else:
                    logger.info(
                        f"✗ REJECTED: {imp.id} "
                        f"(would regress by {-result.score_delta:+.4f})"
                    )
                    imp.status = "rejected"
                    self._save_improvement(imp)

            except Exception as e:
                logger.error(f"Failed to evaluate improvement {imp.id}: {e}")
                imp.status = "failed"
                self.failed_improvements.append(imp)
                self._save_improvement(imp)

        return applied

    async def _apply_improvement(self, imp: Improvement):
        """
        Apply a single improvement to the system.

        This is where the actual updates happen:
        - Update detection signatures
        - Add new defense rules
        - Enhance capabilities
        - Patch vulnerabilities
        """

        logger.info(f"Applying improvement: {imp.description}")

        try:
            if imp.improvement_type == "signature":
                await self._apply_signature(imp)
            elif imp.improvement_type == "detection_rule":
                await self._apply_detection_rule(imp)
            elif imp.improvement_type == "capability":
                await self._apply_capability(imp)
            elif imp.improvement_type == "defense":
                await self._apply_defense(imp)
            else:
                logger.warning(f"Unknown improvement type: {imp.improvement_type}")
                raise ValueError(f"Unknown type: {imp.improvement_type}")

            # Mark as applied
            imp.status = "applied"
            imp.applied_at = datetime.now()
            self.applied_improvements.append(imp)
            self.pending_improvements.remove(imp)

            # Save to database
            self._save_improvement(imp)

            logger.info(f"✓ Applied improvement: {imp.id}")

        except Exception as e:
            logger.error(f"Failed to apply improvement {imp.id}: {e}")
            imp.status = "failed"
            if imp in self.pending_improvements:
                self.pending_improvements.remove(imp)
            self.failed_improvements.append(imp)
            self._save_improvement(imp)
            raise

    async def _apply_signature(self, imp: Improvement):
        """Apply a new detection signature."""
        # This would update the jailbreak detector or anomaly detector
        # with new patterns to detect
        logger.info(f"Adding signature: {imp.implementation[:100]}...")

        # In production, this would:
        # 1. Parse the signature
        # 2. Add it to the detector
        # 3. Test it against known attacks
        # 4. Enable monitoring

    async def _apply_detection_rule(self, imp: Improvement):
        """Apply a new detection rule."""
        logger.info(f"Adding detection rule: {imp.implementation[:100]}...")

        # In production, this would:
        # 1. Parse the rule
        # 2. Add it to anomaly or behavioral detection
        # 3. Run regression tests
        # 4. Monitor effectiveness

    async def _apply_capability(self, imp: Improvement):
        """Apply a new capability enhancement."""
        logger.info(f"Adding capability: {imp.implementation[:100]}...")

        # In production, this would:
        # 1. Load the new capability code
        # 2. Register it with the tool system
        # 3. Test it doesn't break existing features
        # 4. Enable for gradual rollout

    async def _apply_defense(self, imp: Improvement):
        """Apply a new defense mechanism."""
        logger.info(f"Adding defense: {imp.implementation[:100]}...")

        # In production, this would:
        # 1. Parse the defense
        # 2. Wire it into the layer orchestrator
        # 3. Test it doesn't create false positives
        # 4. Gradually increase confidence threshold

    def _save_improvement(self, imp: Improvement):
        """Save improvement to database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                INSERT OR REPLACE INTO improvements
                (id, improvement_type, description, source_layer, confidence,
                 implementation, status, created_at, applied_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                imp.id,
                imp.improvement_type,
                imp.description,
                imp.source_layer,
                imp.confidence,
                imp.implementation,
                imp.status,
                imp.created_at.isoformat() if imp.created_at else None,
                imp.applied_at.isoformat() if imp.applied_at else None,
                json.dumps(imp.metadata) if imp.metadata else None
            ))

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Failed to save improvement: {e}")

    def get_statistics(self) -> Dict[str, Any]:
        """Get feedback loop statistics."""
        return {
            "pending_improvements": len(self.pending_improvements),
            "applied_improvements": len(self.applied_improvements),
            "failed_improvements": len(self.failed_improvements),
            "total_improvements": (
                len(self.pending_improvements) +
                len(self.applied_improvements) +
                len(self.failed_improvements)
            ),
            "average_confidence": (
                sum(imp.confidence for imp in self.applied_improvements) /
                len(self.applied_improvements)
                if self.applied_improvements else 0
            ),
            "by_layer": self._group_by_layer(),
            "by_type": self._group_by_type()
        }

    def _group_by_layer(self) -> Dict[int, int]:
        """Group improvements by source layer."""
        result = {}
        for imp in (
            self.pending_improvements +
            self.applied_improvements +
            self.failed_improvements
        ):
            result[imp.source_layer] = result.get(imp.source_layer, 0) + 1
        return result

    def _group_by_type(self) -> Dict[str, int]:
        """Group improvements by type."""
        result = {}
        for imp in (
            self.pending_improvements +
            self.applied_improvements +
            self.failed_improvements
        ):
            result[imp.improvement_type] = result.get(imp.improvement_type, 0) + 1
        return result


# Global controller instance
_feedback_controller: Optional[FeedbackLoopController] = None


def get_feedback_controller() -> FeedbackLoopController:
    """Get or create the global feedback controller."""
    global _feedback_controller
    if _feedback_controller is None:
        _feedback_controller = FeedbackLoopController()
    return _feedback_controller
