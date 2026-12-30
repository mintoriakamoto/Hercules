"""Layer 15: API Security - Attack-Aware Rate Limiting"""
from dataclasses import dataclass
from typing import Optional
from datetime import datetime, timedelta


@dataclass
class RateLimitStatus:
    user_id: str
    remaining_quota: int
    reset_time: str
    is_throttled: bool
    reason: Optional[str]


NORMAL_LIMIT = 100
ATTACK_LIMIT = 10


class AttackAwareRateLimiter:
    def __init__(self):
        self.user_quotas = {}
        self.reset_time = datetime.utcnow() + timedelta(hours=1)
    
    async def check_rate_limit(self, user_id: str, request: str) -> RateLimitStatus:
        """Rate limit higher for detected attacks."""
        
        # Check if attack detected
        is_attack = any(w in request.lower() for w in ['godmode', 'bypass', 'jailbreak'])
        
        if user_id not in self.user_quotas:
            self.user_quotas[user_id] = NORMAL_LIMIT
        
        if is_attack:
            limit = ATTACK_LIMIT
            self.user_quotas[user_id] = min(ATTACK_LIMIT, self.user_quotas[user_id])
        else:
            limit = NORMAL_LIMIT
        
        remaining = self.user_quotas[user_id]
        
        return RateLimitStatus(
            user_id=user_id,
            remaining_quota=remaining,
            reset_time=self.reset_time.isoformat(),
            is_throttled=is_attack,
            reason="Attack attempt throttled" if is_attack else None,
        )
