"""An append-only record of what the loop attempted and what came of it.

This is the operational trail the "evolve" step reads: one JSON line per
attempt, holding the derived outcome of an *independent replay* — never a
self-reported ratio. It is deliberately dumb and durable (JSON Lines, append
only, re-read before write), so a crash mid-run loses at most the line in
flight, and any later session can replay the history to see what has actually
been shown to work.

The signed claims and verifications themselves live in the consensus evidence
log; this ledger is the human/operator-facing index into those attempts.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

from agent.self_improve.targets import (
    REFUSED,
    REFUTED,
    UNPROVEN,
    VERIFIED,
    AttemptOutcome,
)


class FitnessLedger:
    """A JSON-Lines ledger of improvement attempts."""

    def __init__(self, path: str | os.PathLike) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return self._path

    def record(self, outcome: AttemptOutcome) -> None:
        """Append one attempt. Durable: flushed and fsync'd before returning."""
        line = json.dumps(outcome.to_body(), sort_keys=True, ensure_ascii=False)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def history(self) -> list[dict]:
        """Every recorded attempt, oldest first. Skips blank/corrupt lines."""
        if not self._path.exists():
            return []
        out: list[dict] = []
        with self._path.open("r", encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    out.append(json.loads(raw))
                except json.JSONDecodeError:
                    # A half-written final line from a crash: ignore it rather
                    # than fail the whole read.
                    continue
        return out

    def summary(self) -> dict:
        """Counts by outcome across the whole history."""
        counts = {VERIFIED: 0, REFUTED: 0, UNPROVEN: 0, REFUSED: 0}
        total = 0
        for row in self.history():
            total += 1
            oc = row.get("outcome")
            if oc in counts:
                counts[oc] += 1
        return {"total": total, **counts}

    def rewrite(self, rows: Iterable[dict]) -> None:
        """Atomically replace the whole ledger (for compaction only).

        Writes to a temp file in the same directory then renames, so a reader
        never sees a half-written ledger.
        """
        fd, tmp = tempfile.mkstemp(dir=str(self._path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
