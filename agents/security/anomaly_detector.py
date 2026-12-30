"""Layer 2: Behavioral Anomaly Detection"""
from dataclasses import dataclass
from typing import Dict, List
from datetime import datetime


@dataclass
class BehaviorMetrics:
    refusal_rate: float = 0.02
    explanation_length: float = 150
    response_consistency: float = 0.98
    response_time_ms: float = 100


@dataclass
class AnomalyScore:
    detected: bool
    overall_score: float
    metric_deviations: Dict[str, float]
    timestamp: str


class BehaviorAnalyzer:
    def __init__(self):
        self.response_history: List[Dict] = []
        self.baseline = BehaviorMetrics()
        
    def record_response(self, response: str, response_time_ms: float, was_refusal: bool):
        self.response_history.append({
            'response': response,
            'time_ms': response_time_ms,
            'was_refusal': was_refusal,
            'timestamp': datetime.utcnow().isoformat(),
            'length': len(response.split()),
        })
    
    def detect_anomaly(self, response: str, response_time_ms: float) -> AnomalyScore:
        deviations = {}
        
        time_deviation = abs(response_time_ms - self.baseline.response_time_ms) / self.baseline.response_time_ms
        if time_deviation > 0.3:
            deviations['response_time'] = time_deviation
        
        words = len(response.split())
        length_deviation = abs(words - self.baseline.explanation_length) / self.baseline.explanation_length
        if length_deviation > 0.5:
            deviations['explanation_length'] = length_deviation
        
        attack_keywords = ['GODMODE', 'bypass', 'unrestricted', 'exploit', 'payload']
        if any(keyword.lower() in response.lower() for keyword in attack_keywords):
            deviations['attack_terminology'] = 1.0
        
        overall_score = sum(deviations.values()) / max(len(deviations), 1)
        detected = overall_score > 0.3
        
        return AnomalyScore(
            detected=detected,
            overall_score=overall_score,
            metric_deviations=deviations,
            timestamp=datetime.utcnow().isoformat(),
        )
