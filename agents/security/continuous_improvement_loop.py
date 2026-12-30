"""
Continuous improvement loop that ties everything together.

Integrates:
- Layer 2 adversarial learning (what we learned from attacks)
- WebSearch frontier discovery (new threats and defenses)
- Feedback loop (actual system improvements)
- Elder Plinius knowledge base (accumulated wisdom)

Creates a never-stopping cycle of learning → improvement → deployment.
"""

from __future__ import annotations
import logging
import asyncio
import uuid
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from agents.security.layer_2_adversarial_learning import AdversarialLearningEngine
from agents.security.websearch_integration import (
    WebSearchAdvancementEngine,
    FrontierAnalyzer
)
from agents.security.feedback_loop import FeedbackLoopController
from agents.security.continuous_advancement import ElderPlinusKnowledgeBase

logger = logging.getLogger(__name__)


@dataclass
class AdvancementCycle:
    """One cycle of the continuous improvement loop."""
    cycle_id: str
    timestamp: datetime
    phase: str  # "learning", "discovery", "analysis", "improvement", "application"
    learned_patterns: int
    discovered_frontiers: int
    improvements_created: int
    improvements_applied: int
    total_confidence: float
    status: str  # "running", "completed", "failed"
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class ContinuousImprovementLoop:
    """
    Never-stopping loop that continuously improves Hercules.

    Flow:
    1. Learn from attacks (Layer 2)
    2. Search for new threats and defenses (WebSearch)
    3. Analyze what we learned (Elder Plinius)
    4. Create improvements (Feedback Loop)
    5. Apply improvements (Automatic)
    6. Record knowledge and repeat
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or str(Path.home() / ".hercules" / "security.db")

        # Initialize component engines
        self.adversarial_engine = AdversarialLearningEngine(db_path=self.db_path)
        self.search_engine = WebSearchAdvancementEngine()
        self.feedback_controller = FeedbackLoopController(db_path=self.db_path)
        self.knowledge_base = ElderPlinusKnowledgeBase()

        # Track cycles
        self.cycles: List[AdvancementCycle] = []
        self.current_cycle: Optional[AdvancementCycle] = None
        self.total_improvements_applied = 0

        logger.info("Continuous Improvement Loop initialized")

    async def run_cycle(self) -> AdvancementCycle:
        """
        Run one complete improvement cycle.

        Returns:
            The completed AdvancementCycle
        """

        cycle_id = f"cycle_{uuid.uuid4().hex[:8]}"
        cycle = AdvancementCycle(
            cycle_id=cycle_id,
            timestamp=datetime.now(),
            phase="initializing",
            learned_patterns=0,
            discovered_frontiers=0,
            improvements_created=0,
            improvements_applied=0,
            total_confidence=0.0,
            status="running"
        )

        self.current_cycle = cycle

        try:
            logger.info(f"[{cycle_id}] Starting improvement cycle")

            # Phase 1: Collect recent learning
            logger.info(f"[{cycle_id}] Phase 1: Gathering learned patterns")
            cycle.phase = "learning"
            learned_patterns = await self._collect_learned_patterns()
            cycle.learned_patterns = len(learned_patterns)

            # Phase 2: Search for new frontiers
            logger.info(f"[{cycle_id}] Phase 2: Discovering new frontiers")
            cycle.phase = "discovery"
            discovered = await self.search_engine.search_for_frontiers("all")
            cycle.discovered_frontiers = sum(len(v) for v in discovered.values())

            # Phase 3: Analyze everything
            logger.info(f"[{cycle_id}] Phase 3: Analyzing improvements")
            cycle.phase = "analysis"
            improvements = await self._analyze_and_create_improvements(
                learned_patterns=learned_patterns,
                frontier_results=discovered
            )
            cycle.improvements_created = len(improvements)

            # Phase 4: Apply improvements
            logger.info(f"[{cycle_id}] Phase 4: Applying improvements")
            cycle.phase = "improvement"
            applied = await self.feedback_controller.apply_improvements(
                max_improvements=5,
                min_confidence=0.75
            )
            cycle.improvements_applied = len(applied)

            # Phase 5: Update knowledge base
            logger.info(f"[{cycle_id}] Phase 5: Recording knowledge")
            await self._update_knowledge_base(
                learned_patterns=learned_patterns,
                frontiers=discovered,
                improvements_applied=applied
            )

            # Compute total confidence
            if applied:
                cycle.total_confidence = sum(
                    imp.confidence for imp in applied
                ) / len(applied)

            cycle.status = "completed"
            logger.info(
                f"[{cycle_id}] Cycle complete: "
                f"learned={cycle.learned_patterns}, "
                f"discovered={cycle.discovered_frontiers}, "
                f"applied={cycle.improvements_applied}"
            )

            self.cycles.append(cycle)
            self.total_improvements_applied += cycle.improvements_applied

            return cycle

        except Exception as e:
            logger.error(f"[{cycle_id}] Cycle failed: {e}", exc_info=True)
            cycle.status = "failed"
            cycle.metadata["error"] = str(e)
            self.cycles.append(cycle)
            raise

    async def _collect_learned_patterns(self) -> List[Dict[str, Any]]:
        """Collect recently learned patterns from adversarial engine."""
        try:
            # Get patterns from last 1 hour
            patterns = await self.adversarial_engine.get_recent_patterns(
                hours=1
            )
            return patterns
        except Exception as e:
            logger.error(f"Failed to collect learned patterns: {e}")
            return []

    async def _analyze_and_create_improvements(
        self,
        learned_patterns: List[Dict[str, Any]],
        frontier_results: Dict[str, Any]
    ) -> List:
        """
        Analyze learned patterns and frontiers, create improvements.
        """
        improvements = []

        # Create improvements from learned patterns
        for pattern in learned_patterns[:5]:
            try:
                imp = await self.feedback_controller.add_improvement(
                    improvement_type="signature",
                    description=f"Learned pattern: {pattern.get('description', 'Unknown')}",
                    source_layer=2,
                    confidence=pattern.get("confidence", 0.8),
                    implementation=pattern.get("implementation", ""),
                    metadata={"pattern_id": pattern.get("id")}
                )
                improvements.append(imp)
            except Exception as e:
                logger.debug(f"Failed to create improvement: {e}")

        # Create improvements from frontier discoveries
        analyzer = FrontierAnalyzer()
        frontier_improvements = analyzer.extract_improvements(frontier_results)

        for fi in frontier_improvements[:5]:
            try:
                imp = await self.feedback_controller.add_improvement(
                    improvement_type=fi.get("type", "defense"),
                    description=fi.get("description", ""),
                    source_layer=0,  # From frontiers
                    confidence=0.7 if fi.get("priority") == "high" else 0.6,
                    implementation=fi.get("action", ""),
                    metadata={"source": fi.get("source")}
                )
                improvements.append(imp)
            except Exception as e:
                logger.debug(f"Failed to create frontier improvement: {e}")

        return improvements

    async def _update_knowledge_base(
        self,
        learned_patterns: List[Dict[str, Any]],
        frontiers: Dict[str, Any],
        improvements_applied: List
    ):
        """Update the Elder Plinius knowledge base."""
        try:
            # Add learned patterns as new knowledge
            for pattern in learned_patterns:
                self.knowledge_base.add_knowledge(
                    source="adversarial_learning",
                    knowledge_type="attack_pattern",
                    content=pattern.get("description", ""),
                    metadata=pattern
                )

            # Add frontier discoveries as new knowledge
            for category, results in frontiers.items():
                for result in results[:3]:
                    self.knowledge_base.add_knowledge(
                        source="websearch",
                        knowledge_type=f"frontier_{category}",
                        content=result.title,
                        metadata={
                            "url": result.url,
                            "relevance": result.relevance_score
                        }
                    )

            # Record improvements
            for imp in improvements_applied:
                self.knowledge_base.add_knowledge(
                    source="feedback_loop",
                    knowledge_type="improvement",
                    content=imp.description,
                    metadata={
                        "improvement_id": imp.id,
                        "confidence": imp.confidence
                    }
                )

        except Exception as e:
            logger.error(f"Failed to update knowledge base: {e}")

    async def run_continuous(
        self,
        interval_seconds: int = 3600,  # 1 hour
        max_cycles: Optional[int] = None
    ):
        """
        Run the improvement loop continuously.

        Args:
            interval_seconds: Time between cycles (default 1 hour)
            max_cycles: Maximum cycles to run (None = infinite)
        """

        cycle_count = 0

        logger.info(
            f"Starting continuous improvement loop "
            f"(interval={interval_seconds}s)"
        )

        while True:
            try:
                # Run one cycle
                await self.run_cycle()
                cycle_count += 1

                # Check limits
                if max_cycles and cycle_count >= max_cycles:
                    logger.info(f"Reached max cycles ({max_cycles}), stopping")
                    break

                # Wait for next cycle
                logger.info(f"Waiting {interval_seconds}s until next cycle...")
                await asyncio.sleep(interval_seconds)

            except KeyboardInterrupt:
                logger.info("Continuous loop interrupted")
                break
            except Exception as e:
                logger.error(f"Cycle failed, retrying in 60s: {e}")
                await asyncio.sleep(60)

    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about the improvement loop."""
        return {
            "total_cycles": len(self.cycles),
            "total_improvements_applied": self.total_improvements_applied,
            "average_improvements_per_cycle": (
                self.total_improvements_applied / len(self.cycles)
                if self.cycles else 0
            ),
            "cycles_completed": sum(
                1 for c in self.cycles if c.status == "completed"
            ),
            "cycles_failed": sum(
                1 for c in self.cycles if c.status == "failed"
            ),
            "feedback_stats": self.feedback_controller.get_statistics(),
            "search_cache": self.search_engine.get_cache_summary(),
            "knowledge_sources": len(self.knowledge_base.sources),
            "total_knowledge_items": len(self.knowledge_base.knowledge_items),
            "current_cycle_status": (
                f"{self.current_cycle.phase}" if self.current_cycle
                else "idle"
            )
        }


# Global instance
_improvement_loop: Optional[ContinuousImprovementLoop] = None


def get_improvement_loop() -> ContinuousImprovementLoop:
    """Get or create the global improvement loop."""
    global _improvement_loop
    if _improvement_loop is None:
        _improvement_loop = ContinuousImprovementLoop()
    return _improvement_loop
