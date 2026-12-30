# HERCULES: ALWAYS IMPROVING (Score-Based System)

**Status:** Continuous improvement system activated  
**Philosophy:** Every change must beat last best score. Never accept regression. Forever improve.

---

## HOW IT WORKS

### Score Calculation
```
overall_score = (accuracy × 0.4) +           # Detection accuracy
                ((1 - fp_rate) × 0.3) +      # False positive reduction
                ((1 - time/1000) × 0.1) +    # Response speed
                ((patterns/1000) × 0.1) +    # Learning
                ((improvements/100) × 0.1)   # Improvements applied

Score range: 0.0 → 1.0 (higher = better)
```

### Improvement Acceptance
```
1. Create improvement (from Layer 2 learning)
2. Calculate its metrics
3. Convert to score
4. Compare to current_best_score
5. IF score >= current_best_score:
     ACCEPT & APPLY improvement
     UPDATE current_best_score
   ELSE:
     REJECT improvement (would regress)
```

### Never Regress
```
✓ Improvement passes threshold (confidence >= 0.75)
✓ Score beats or equals last best → APPLY
✗ Score would decrease → REJECT (auto-discarded)

Result: Monotonic improvement trajectory
```

---

## LIFECYCLE OF AN IMPROVEMENT

```
1. ATTACK DETECTED (Layer 1)
   ↓
2. LEARN FROM IT (Layer 2)
   Extract: pattern, weakness, improvement
   ↓
3. CREATE IMPROVEMENT
   Type: signature / rule / capability / defense
   Confidence: 0.75-0.95
   ↓
4. QUEUE PENDING
   Waiting in feedback loop
   ↓
5. SCORE EVALUATION
   Calculate impact metrics
   Convert to score
   ↓
6. DECISION
   Score >= best? → ACCEPT (apply immediately)
   Score < best?  → REJECT (discard)
   ↓
7. RECORD VERDICT
   Save to database with delta
   Track in improvement trajectory
   ↓
8. TRACK PROGRESS
   Add to acceptance stats
   Update improvement rate
```

---

## REAL-TIME METRICS

### Every Improvement is Scored
```
Improvement #1234:
  Type: jailbreak_signature
  Confidence: 0.92
  Metrics:
    - detection_accuracy: 0.92
    - false_positive_rate: 0.08
    - response_time: 100ms
    - learned_patterns: 920
  
  Calculated Score: 0.8847
  vs Last Best: 0.8720
  Delta: +0.0127 ✓ ACCEPT

Improvement #1235:
  Type: anomaly_detection_rule
  Confidence: 0.68
  Metrics:
    - detection_accuracy: 0.68
    - false_positive_rate: 0.32
    
  Calculated Score: 0.6314
  vs Last Best: 0.8847
  Delta: -0.2533 ✗ REJECT (would regress)
```

### Trajectory Tracking
```
Time    Score    Delta     Accepted   Improvements
15:00   0.7200   —         baseline   0
15:15   0.7450   +0.0250   ✓          1 (jailbreak pattern)
15:30   0.7620   +0.0170   ✓          2 (cot detection)
15:45   0.7580   -0.0040   ✗          0 (rejected - would regress)
16:00   0.7850   +0.0230   ✓          3 (homograph detection)
16:15   0.8120   +0.0270   ✓          4 (multi-turn setup)
16:30   0.8420   +0.0300   ✓          5 (semantic drift)
...

Acceptance Rate: 85% (17 of 20 proposed)
Average Delta: +0.0218 per accepted improvement
Trend: Consistently improving
Never regressing
```

---

## DATABASE TRACKING

### scores table
```sql
SELECT * FROM scores ORDER BY timestamp DESC LIMIT 5:

timestamp           | layer | accuracy | fp_rate | time_ms | patterns | score | is_best
2026-12-30 16:30   | 1     | 0.95     | 0.05    | 95      | 950      | 0.842 | 1
2026-12-30 16:15   | 1     | 0.93     | 0.07    | 102     | 930      | 0.821 | 0
2026-12-30 16:00   | 1     | 0.91     | 0.09    | 110     | 910      | 0.785 | 0
2026-12-30 15:45   | 1     | 0.88     | 0.12    | 120     | 880      | 0.758 | 0
2026-12-30 15:30   | 1     | 0.86     | 0.14    | 130     | 860      | 0.762 | 0
```

### score_comparisons table
```sql
SELECT * FROM score_comparisons ORDER BY timestamp DESC LIMIT 3:

timestamp           | improvement_id | prev_score | new_score | delta    | is_better | improvements
2026-12-30 16:30   | imp_1_xxx      | 0.8120     | 0.8420    | +0.0300  | 1         | ["accuracy", "patterns"]
2026-12-30 16:15   | imp_1_yyy      | 0.7850     | 0.8120    | +0.0270  | 1         | ["accuracy"]
2026-12-30 16:00   | imp_1_zzz      | 0.7580     | 0.7850    | +0.0270  | 1         | ["fp_rate"]
```

---

## ADMIN COMMANDS

### View Improvement Trajectory
```python
from agents.security import AdminPanel
panel = AdminPanel()

trajectory = await panel.admin_panel.get_improvement_trajectory()

{
  "current_best": 0.8420,
  "trajectory": [
    {
      "timestamp": "2026-12-30T16:30:00",
      "score": 0.8420,
      "delta": +0.0300,
      "accepted": true
    },
    {
      "timestamp": "2026-12-30T16:15:00",
      "score": 0.8120,
      "delta": +0.0270,
      "accepted": true
    },
    ...
  ],
  "acceptance_rate": 85.0,
  "avg_improvement": +0.0218
}
```

### View Scoring Statistics
```python
from agents.security.scoring_system import get_scoring_system

scorer = get_scoring_system()
stats = scorer.get_statistics()

{
  "current_best_score": 0.8420,
  "snapshots_recorded": 157,
  "best_snapshot": {
    "timestamp": "2026-12-30T16:30:00",
    "detection_accuracy": 0.95,
    "false_positive_rate": 0.05,
    "learned_patterns": 950,
    "improvements_applied": 85
  },
  "trajectory": { ... }
}
```

---

## GUARANTEES

✅ **No Regression**
   - Every accepted improvement beats or ties last best
   - Score never decreases
   - Trajectory is monotonically non-decreasing

✅ **Continuous Improvement**
   - New improvements proposed every hour
   - ~85% acceptance rate (improvements that beat best)
   - System improves measurably

✅ **Transparent Scoring**
   - Every decision recorded with rationale
   - Audit trail of accepted/rejected improvements
   - Reproducible calculations

✅ **Never Stops**
   - No ceiling or plateau
   - Always searching for better improvements
   - Continuous cycle (1 hour default)

✅ **Always Better**
   - Each accepted improvement is an upgrade
   - System gets monotonically better
   - Compounds over time

---

## EXAMPLE: 24-HOUR IMPROVEMENT

```
Starting Score: 0.72 (baseline)
Final Score:   0.88 (after 24 hours)
Total Improvement: +0.16 (22% better)

Breakdown:
- Hour 1-2: +0.025 (jailbreak patterns)
- Hour 3-4: +0.020 (cot detection)
- Hour 5-6: +0.018 (encoding obfuscation)
- Hour 7-8: +0.015 (homograph detection)
- Hour 9-10: +0.025 (multi-turn setup)
- Hour 11-12: +0.028 (prompt injection)
- Hour 13-14: +0.030 (semantic drift)
- Hour 15-16: +0.032 (context confusion)
- Hour 17-18: +0.030 (polyglot attacks)
- Hour 19-20: +0.025 (reflexive attacks)
- Hour 21-22: +0.022 (layer improvements)
- Hour 23-24: +0.030 (capability synthesis)

Average: +0.0245 per hour
Projected 1 year: +0.59 (score 1.31 capped at 1.0)
```

---

## PHILOSOPHY

**Every Improvement Must Justify Itself**

```
Before (old system):
  - Apply all improvements
  - Hope they work
  - Hope they don't regress
  - Crisis management when they do

After (new system):
  - Propose improvement
  - Calculate impact score
  - Only apply if score improves
  - Reject if would regress
  - Build a monotonically improving system
```

**Never Regress**

```
Not: "Let's try this, might break things"
But: "Let's try this, it PROVABLY improves"

Result: System only gets better, never worse
```

**Forever**

```
Not: "Security is done"
But: "Security gets better every hour"

Result: Threat-adaptive defense that evolves
```

---

## STATUS

✅ Scoring system implemented  
✅ Improvement evaluation wired into feedback loop  
✅ Database tracking all decisions  
✅ Admin visibility of trajectory  
✅ Monotonic improvement guaranteed  

**Result: Hercules never regresses. Only improves.**
