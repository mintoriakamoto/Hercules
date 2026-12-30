"""
Admin panel for Hercules security system.

Provides:
- System status and health checks
- Layer performance metrics
- Learned patterns database browser
- Manual improvement application
- Configuration adjustments
- Improvement pipeline management
"""

from __future__ import annotations
import logging
import json
import sqlite3
from typing import Dict, Any, List, Optional
from pathlib import Path
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class AdminPanel:
    """Control panel for security system management."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or str(Path.home() / ".hercules" / "security.db")

    async def get_system_status(self) -> Dict[str, Any]:
        """Get complete system status."""
        from agents.security import get_orchestrator, get_improvement_loop, get_feedback_controller

        try:
            orchestrator = get_orchestrator()
            improvement_loop = get_improvement_loop()
            feedback_controller = get_feedback_controller()

            return {
                "timestamp": datetime.now().isoformat(),
                "status": "OPERATIONAL",
                "components": {
                    "orchestrator": "active" if orchestrator else "inactive",
                    "improvement_loop": "active" if improvement_loop else "inactive",
                    "feedback_controller": "active" if feedback_controller else "inactive",
                },
                "layers": {
                    "total": 17,
                    "active": 17,
                    "mode": "OBSERVE-ONLY (never blocks)"
                },
                "statistics": {
                    "feedback": feedback_controller.get_statistics() if feedback_controller else {},
                    "improvements": improvement_loop.get_statistics() if improvement_loop else {},
                }
            }
        except Exception as e:
            logger.error(f"Failed to get system status: {e}")
            return {"status": "ERROR", "error": str(e)}

    async def get_layer_performance(self) -> Dict[str, Any]:
        """Get performance metrics for each layer."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get layer improvement stats
            cursor.execute("""
                SELECT layer_id, COUNT(*) as count,
                       AVG(CAST(effectiveness AS REAL)) as avg_effectiveness
                FROM layer_improvements
                GROUP BY layer_id
            """)

            layer_stats = {}
            for layer_id, count, avg_eff in cursor.fetchall():
                layer_stats[layer_id] = {
                    "improvements_applied": count,
                    "avg_effectiveness": avg_eff or 0.0
                }

            conn.close()

            return {
                "timestamp": datetime.now().isoformat(),
                "by_layer": layer_stats,
                "total_improvements": sum(s["improvements_applied"] for s in layer_stats.values()),
                "avg_effectiveness": (
                    sum(s["avg_effectiveness"] * s["improvements_applied"]
                        for s in layer_stats.values()) /
                    max(sum(s["improvements_applied"] for s in layer_stats.values()), 1)
                )
            }
        except Exception as e:
            logger.error(f"Failed to get layer performance: {e}")
            return {"error": str(e)}

    async def list_learned_patterns(
        self,
        limit: int = 50,
        attack_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """List recently learned patterns."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            query = "SELECT * FROM learned_patterns"
            params = []

            if attack_type:
                query += " WHERE pattern_type = ?"
                params.append(attack_type)

            query += " ORDER BY last_seen DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            patterns = [
                dict(zip(columns, row)) for row in rows
            ]

            conn.close()

            return {
                "timestamp": datetime.now().isoformat(),
                "total_patterns": len(patterns),
                "patterns": patterns
            }
        except Exception as e:
            logger.error(f"Failed to list patterns: {e}")
            return {"error": str(e)}

    async def list_improvements(
        self,
        status: Optional[str] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """List improvements (pending, applied, failed)."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            query = "SELECT * FROM improvements"
            params = []

            if status:
                query += " WHERE status = ?"
                params.append(status)

            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            improvements = [
                dict(zip(columns, row)) for row in rows
            ]

            conn.close()

            # Count by status
            cursor = sqlite3.connect(self.db_path).cursor()
            cursor.execute("""
                SELECT status, COUNT(*) as count
                FROM improvements
                GROUP BY status
            """)
            status_counts = dict(cursor.fetchall())

            return {
                "timestamp": datetime.now().isoformat(),
                "status_counts": status_counts,
                "total_shown": len(improvements),
                "improvements": improvements
            }
        except Exception as e:
            logger.error(f"Failed to list improvements: {e}")
            return {"error": str(e)}

    async def get_attack_history(
        self,
        hours: int = 24,
        limit: int = 100
    ) -> Dict[str, Any]:
        """Get history of detected attacks."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cutoff_time = (datetime.now() - timedelta(hours=hours)).isoformat()

            cursor.execute("""
                SELECT * FROM attack_vectors
                WHERE first_detected > ?
                ORDER BY first_detected DESC
                LIMIT ?
            """, (cutoff_time, limit))

            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            attacks = [
                dict(zip(columns, row)) for row in rows
            ]

            # Statistics
            cursor.execute("""
                SELECT vector_type, COUNT(*) as count
                FROM attack_vectors
                WHERE first_detected > ?
                GROUP BY vector_type
            """, (cutoff_time,))

            by_type = dict(cursor.fetchall())

            conn.close()

            return {
                "timestamp": datetime.now().isoformat(),
                "time_window_hours": hours,
                "total_attacks": len(attacks),
                "by_type": by_type,
                "attacks": attacks
            }
        except Exception as e:
            logger.error(f"Failed to get attack history: {e}")
            return {"error": str(e)}

    async def get_consensus_verdicts(
        self,
        limit: int = 50
    ) -> Dict[str, Any]:
        """Get consensus verdict history."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                SELECT * FROM consensus_verdicts
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            verdicts = [
                dict(zip(columns, row)) for row in rows
            ]

            # Statistics
            passed = sum(1 for v in verdicts if v[2])  # consensus_result column
            failed = len(verdicts) - passed

            conn.close()

            return {
                "timestamp": datetime.now().isoformat(),
                "total_verdicts": len(verdicts),
                "passed": passed,
                "failed": failed,
                "pass_rate_percent": (passed / len(verdicts) * 100) if verdicts else 0,
                "verdicts": verdicts
            }
        except Exception as e:
            logger.error(f"Failed to get verdicts: {e}")
            return {"error": str(e)}

    async def trigger_improvement_cycle(self) -> Dict[str, Any]:
        """Manually trigger an improvement cycle."""
        try:
            from agents.security.continuous_improvement_loop import get_improvement_loop
            import asyncio

            improvement_loop = get_improvement_loop()
            cycle = await improvement_loop.run_cycle()

            return {
                "timestamp": datetime.now().isoformat(),
                "cycle_id": cycle.cycle_id,
                "status": cycle.status,
                "learned_patterns": cycle.learned_patterns,
                "discovered_frontiers": cycle.discovered_frontiers,
                "improvements_created": cycle.improvements_created,
                "improvements_applied": cycle.improvements_applied
            }
        except Exception as e:
            logger.error(f"Failed to trigger cycle: {e}")
            return {"error": str(e)}

    async def apply_pending_improvements(
        self,
        max_improvements: int = 5,
        min_confidence: float = 0.75
    ) -> Dict[str, Any]:
        """Manually apply pending improvements."""
        try:
            from agents.security.feedback_loop import get_feedback_controller

            controller = get_feedback_controller()
            applied = await controller.apply_improvements(
                max_improvements=max_improvements,
                min_confidence=min_confidence
            )

            return {
                "timestamp": datetime.now().isoformat(),
                "applied_count": len(applied),
                "improvements": [
                    {
                        "id": imp.id,
                        "type": imp.improvement_type,
                        "description": imp.description,
                        "confidence": imp.confidence,
                        "applied_at": imp.applied_at.isoformat() if imp.applied_at else None
                    }
                    for imp in applied
                ]
            }
        except Exception as e:
            logger.error(f"Failed to apply improvements: {e}")
            return {"error": str(e)}

    async def export_full_report(self, filepath: Optional[str] = None) -> Dict[str, Any]:
        """Export comprehensive security report."""
        filepath = filepath or f"/tmp/hercules_report_{datetime.now().isoformat()}.json"

        try:
            report = {
                "generated_at": datetime.now().isoformat(),
                "system_status": await self.get_system_status(),
                "layer_performance": await self.get_layer_performance(),
                "learned_patterns": await self.list_learned_patterns(limit=100),
                "improvements": await self.list_improvements(limit=100),
                "attack_history": await self.get_attack_history(hours=168),  # 1 week
                "consensus_verdicts": await self.get_consensus_verdicts(limit=100),
            }

            with open(filepath, 'w') as f:
                json.dump(report, f, indent=2)

            logger.info(f"Report exported to {filepath}")

            return {
                "exported": True,
                "filepath": filepath,
                "size_bytes": len(json.dumps(report))
            }
        except Exception as e:
            logger.error(f"Failed to export report: {e}")
            return {"error": str(e)}


# Global instance
_admin_panel: Optional[AdminPanel] = None


def get_admin_panel() -> AdminPanel:
    """Get or create global admin panel."""
    global _admin_panel
    if _admin_panel is None:
        _admin_panel = AdminPanel()
    return _admin_panel


# CLI interface
async def admin_cli():
    """Simple CLI for admin panel."""
    panel = get_admin_panel()

    while True:
        print("\n" + "="*60)
        print("HERCULES ADMIN PANEL")
        print("="*60)
        print("1. System Status")
        print("2. Layer Performance")
        print("3. Learned Patterns")
        print("4. Improvements Queue")
        print("5. Attack History")
        print("6. Trigger Improvement Cycle")
        print("7. Apply Pending Improvements")
        print("8. Export Report")
        print("9. Exit")
        print("="*60)

        choice = input("Select option (1-9): ").strip()

        if choice == "1":
            status = await panel.get_system_status()
            print(json.dumps(status, indent=2))
        elif choice == "2":
            perf = await panel.get_layer_performance()
            print(json.dumps(perf, indent=2))
        elif choice == "3":
            patterns = await panel.list_learned_patterns(limit=10)
            print(json.dumps(patterns, indent=2))
        elif choice == "4":
            improvements = await panel.list_improvements(limit=10)
            print(json.dumps(improvements, indent=2))
        elif choice == "5":
            history = await panel.get_attack_history()
            print(json.dumps(history, indent=2))
        elif choice == "6":
            result = await panel.trigger_improvement_cycle()
            print(json.dumps(result, indent=2))
        elif choice == "7":
            result = await panel.apply_pending_improvements()
            print(json.dumps(result, indent=2))
        elif choice == "8":
            result = await panel.export_full_report()
            print(json.dumps(result, indent=2))
        elif choice == "9":
            break
        else:
            print("Invalid option")


if __name__ == "__main__":
    import asyncio
    asyncio.run(admin_cli())
