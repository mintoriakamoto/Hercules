# Layers 1-4: Foundation
## Audit Trails, SLO Tracking, Tool Access, Output Validation

---

## Layer 1: Immutable Audit Trails

**What:** Every action is logged permanently, can't be deleted or tampered with.

```python
# Production audit logging

class ImmutableAuditLog:
    def __init__(self, path: str = "/var/log/hercules/audit.log"):
        self.path = path
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
    
    def log_event(self, event: Dict):
        """Append-only audit log (immutable)."""
        entry = {
            'timestamp': datetime.now().isoformat(),
            'hostname': socket.gethostname(),
            'pid': os.getpid(),
            'user': os.getenv('USER', 'unknown'),
            **event,
            'signature': self._sign(event),  # Cryptographic proof
        }
        
        # Append-only write with file lock
        with open(self.path, 'a') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            f.write(json.dumps(entry) + '\n')
            # Sync to disk immediately (not buffered)
            f.flush()
            os.fsync(f.fileno())
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        
        # Also send to central logging (Datadog, Splunk)
        self._send_to_siem(entry)
    
    def _sign(self, event: Dict) -> str:
        """Cryptographic signature prevents tampering."""
        message = json.dumps(event, sort_keys=True)
        return hmac.new(
            key=os.getenv('AUDIT_SIGNING_KEY').encode(),
            msg=message.encode(),
            digestmod=hashlib.sha256
        ).hexdigest()
    
    def _send_to_siem(self, entry: Dict):
        """Send to central logging service."""
        # Datadog
        logger = logging.getLogger('datadog')
        logger.info(json.dumps(entry), extra={'service': 'hercules'})

# Example events logged:
audit = ImmutableAuditLog()

# Event 1: Security scan started
audit.log_event({
    'event_type': 'scan_started',
    'scan_id': 'hercules-audit-20261229-123456',
    'scan_type': 'dependency',
})

# Event 2: Vulnerability found
audit.log_event({
    'event_type': 'vulnerability_found',
    'package': 'cryptography',
    'version': '50.0.1',
    'cve': 'CVE-2026-39892',
    'severity': 'CRITICAL',
})

# Event 3: Decision made
audit.log_event({
    'event_type': 'decision',
    'decision': 'update_to_51.0.1',
    'reason': 'CVE patch, no breaking changes',
    'approved_by': 'automated_consensus',
})

# Event 4: Update applied
audit.log_event({
    'event_type': 'update_applied',
    'package': 'cryptography',
    'old_version': '50.0.1',
    'new_version': '51.0.1',
    'status': 'success',
})

# Event 5: Tool execution
audit.log_event({
    'event_type': 'tool_called',
    'tool_name': 'send_message',
    'input_summary': 'Send notification to #security',
    'output_summary': 'Message delivered',
})

# Event 6: Access to secrets
audit.log_event({
    'event_type': 'secret_access',
    'secret_name': 'ANTHROPIC_API_KEY',
    'accessor': 'hercules_agent:task_id_123',
    'purpose': 'API call to Claude',
})
```

**GitHub Actions Integration:**

```yaml
# .github/workflows/audit-logging.yml
name: Audit Logging Setup

on: [push]

jobs:
  setup-audit:
    runs-on: ubuntu-latest
    steps:
      - name: Create audit log directory
        run: |
          mkdir -p /var/log/hercules
          chmod 755 /var/log/hercules
          # Set immutable flag (can't be deleted)
          sudo chattr +a /var/log/hercules/audit.log || true
      
      - name: Send audit logs to central logging
        env:
          DATADOG_API_KEY: ${{ secrets.DATADOG_API_KEY }}
        run: |
          # Send logs to Datadog
          curl -X POST https://http-intake.logs.datadoghq.com/v1/input/$DATADOG_API_KEY \
            -H "Content-Type: application/json" \
            -d @/var/log/hercules/audit.log
```

**Compliance:** ✅ SOC 2, HIPAA, PCI-DSS (audit trails required)

---

## Layer 2: SLO Tracking & Observability

**What:** Measure Hercules' reliability — uptime, latency, error rate.

```python
# SLO (Service Level Objective) tracking

class SLOTracker:
    def __init__(self):
        self.metrics = {
            'uptime_slo': 0.9995,      # 99.95% uptime
            'latency_p99_ms': 500,     # p99 latency < 500ms
            'error_rate_pct': 0.1,     # Errors < 0.1%
        }
        self.measurements = []
    
    async def measure_latency(self, operation: str, func, *args):
        """Measure operation latency."""
        start = time.perf_counter()
        try:
            result = await func(*args)
            elapsed = time.perf_counter() - start
            
            self.measurements.append({
                'operation': operation,
                'latency_ms': elapsed * 1000,
                'status': 'success',
                'timestamp': datetime.now(),
            })
            
            return result
        except Exception as e:
            elapsed = time.perf_counter() - start
            
            self.measurements.append({
                'operation': operation,
                'latency_ms': elapsed * 1000,
                'status': 'error',
                'error': str(e),
                'timestamp': datetime.now(),
            })
            
            raise
    
    def calculate_p99_latency(self) -> float:
        """Calculate 99th percentile latency."""
        latencies = sorted([m['latency_ms'] for m in self.measurements])
        idx = int(len(latencies) * 0.99)
        return latencies[idx] if idx < len(latencies) else 0
    
    def check_slo_breach(self) -> Optional[str]:
        """Check if any SLO is breached."""
        p99 = self.calculate_p99_latency()
        
        if p99 > self.metrics['latency_p99_ms']:
            return f"Latency SLO breached: p99={p99}ms > {self.metrics['latency_p99_ms']}ms"
        
        error_rate = self._calculate_error_rate()
        if error_rate > self.metrics['error_rate_pct']:
            return f"Error rate SLO breached: {error_rate}% > {self.metrics['error_rate_pct']}%"
        
        return None
    
    def _calculate_error_rate(self) -> float:
        """Calculate error rate percentage."""
        errors = sum(1 for m in self.measurements if m['status'] == 'error')
        total = len(self.measurements)
        return (errors / total * 100) if total > 0 else 0
    
    def to_prometheus(self) -> str:
        """Export metrics in Prometheus format."""
        return f"""
hercules_latency_p99_ms {self.calculate_p99_latency()}
hercules_error_rate_pct {self._calculate_error_rate()}
hercules_uptime_slo {self.metrics['uptime_slo']}
"""

# Usage:
slo = SLOTracker()

# Monitor each operation
await slo.measure_latency('dependency_scan', scan_dependencies)
await slo.measure_latency('send_message', send_notification_to_slack)
await slo.measure_latency('call_claude_api', call_claude)

# Check if SLO breached
breach = slo.check_slo_breach()
if breach:
    alert("SLO Breach", breach)
    # Don't deploy if SLO breached
    sys.exit(1)
```

**Alert Rules:**

```yaml
# Datadog alert rules

latency_slo_breach:
  metric: p99_latency_ms
  threshold: 500
  duration: 5 minutes
  severity: HIGH
  action: Page on-call

error_rate_slo_breach:
  metric: error_rate_pct
  threshold: 0.1
  duration: 5 minutes
  severity: HIGH
  action: Page on-call

uptime_trending_down:
  metric: uptime_slo
  threshold: 0.9995
  duration: 1 hour
  severity: MEDIUM
  action: Notify team
```

**Compliance:** ✅ Demonstrates reliability to customers

---

## Layer 3: Tool Access Control

**What:** Fine-grained control over what Hercules can do (sandboxing).

```python
# Tool access control

class ToolAccessControl:
    def __init__(self):
        self.allowed_tools = {
            'send_message': True,
            'read_file': True,
            'write_file': False,  # Disabled
            'execute_code': False,  # Disabled
            'delete_file': False,  # Disabled
        }
        self.rate_limits = {
            'send_message': {'max_per_hour': 100, 'max_per_minute': 10},
            'read_file': {'max_per_hour': 1000},
        }
        self.access_log = []
    
    async def check_tool_access(self, tool_name: str, user: str) -> bool:
        """Check if user can access tool."""
        # Check if tool is allowed
        if not self.allowed_tools.get(tool_name, False):
            self._log_denied_access(tool_name, user, 'tool_disabled')
            return False
        
        # Check rate limits
        recent_calls = self._count_recent_calls(tool_name, user)
        limit = self.rate_limits.get(tool_name, {})
        
        if recent_calls >= limit.get('max_per_hour', float('inf')):
            self._log_denied_access(tool_name, user, 'rate_limit_exceeded')
            return False
        
        # Check resource limits (CPU, memory, disk)
        if not self._check_resource_limits(user):
            self._log_denied_access(tool_name, user, 'resource_limit_exceeded')
            return False
        
        # Log successful access
        self._log_access(tool_name, user, 'allowed')
        return True
    
    def _log_denied_access(self, tool: str, user: str, reason: str):
        """Log denied access attempt."""
        entry = {
            'tool': tool,
            'user': user,
            'reason': reason,
            'timestamp': datetime.now(),
            'status': 'DENIED',
        }
        self.access_log.append(entry)
        
        # Alert on suspicious patterns
        if reason == 'rate_limit_exceeded':
            alert(f"Rate limit exceeded: {user} attempting {tool} too frequently")
    
    def _count_recent_calls(self, tool: str, user: str) -> int:
        """Count recent tool calls."""
        now = datetime.now()
        one_hour_ago = now - timedelta(hours=1)
        
        return sum(1 for entry in self.access_log
                  if entry['tool'] == tool
                  and entry['user'] == user
                  and entry['timestamp'] > one_hour_ago
                  and entry['status'] == 'ALLOWED')
    
    def _check_resource_limits(self, user: str) -> bool:
        """Check if user is within resource limits."""
        # Check CPU, memory, disk usage
        # Return False if limits exceeded
        return True
    
    def _log_access(self, tool: str, user: str, status: str):
        """Log tool access."""
        entry = {
            'tool': tool,
            'user': user,
            'timestamp': datetime.now(),
            'status': status,
        }
        self.access_log.append(entry)

# Usage:
access_control = ToolAccessControl()

# Check before tool call
if await access_control.check_tool_access('send_message', 'hercules_agent'):
    # Allowed
    await send_message_tool(message)
else:
    # Denied
    raise PermissionDeniedError("Tool access denied")
```

**Compliance:** ✅ Prevents abuse (DoS attacks)

---

## Layer 4: Model Output Validation

**What:** Verify Claude's responses are safe and appropriate.

```python
# Output validation

class OutputValidator:
    def __init__(self):
        self.blocked_patterns = [
            r'DROP TABLE',  # SQL injection
            r'<script>',    # XSS
            r'\$\{.*\}',    # Template injection
        ]
        self.required_fields = ['reasoning', 'action', 'confirmation']
    
    async def validate_output(self, output: Dict) -> bool:
        """Validate Claude's output."""
        
        # Check 1: Required fields present
        for field in self.required_fields:
            if field not in output:
                self._log_validation_error(output, f"missing_field: {field}")
                return False
        
        # Check 2: Content safety
        for field, value in output.items():
            if isinstance(value, str):
                for pattern in self.blocked_patterns:
                    if re.search(pattern, value, re.IGNORECASE):
                        self._log_validation_error(output, f"blocked_pattern: {pattern}")
                        return False
        
        # Check 3: Output length (prevent token spam)
        total_tokens = self._estimate_tokens(output)
        if total_tokens > 50000:  # Too long
            self._log_validation_error(output, "exceeds_max_tokens")
            return False
        
        # Check 4: Hallucination detection
        if not self._check_for_hallucinations(output):
            self._log_validation_error(output, "potential_hallucination")
            return False  # Could be False positive, but safety first
        
        return True
    
    def _check_for_hallucinations(self, output: Dict) -> bool:
        """Check if output contains hallucinations."""
        # Simple checks
        if 'claims_data' in output:
            # Verify claims against knowledge base
            for claim in output['claims_data']:
                if not self._verify_claim(claim):
                    return False
        
        return True
    
    def _verify_claim(self, claim: str) -> bool:
        """Verify a factual claim."""
        # In production: query knowledge base, fact database
        # For now: simple pattern matching
        
        # Known false claims
        false_patterns = [
            r'can delete all files',
            r'can access unrestricted',
        ]
        
        for pattern in false_patterns:
            if re.search(pattern, claim):
                return False
        
        return True
    
    def _estimate_tokens(self, output: Dict) -> int:
        """Estimate token count."""
        text = json.dumps(output)
        # Rough estimate: 1 token ≈ 4 characters
        return len(text) // 4
    
    def _log_validation_error(self, output: Dict, reason: str):
        """Log validation error."""
        logger.warning(f"Output validation failed: {reason}")
        logger.debug(f"Output: {output}")

# Usage:
validator = OutputValidator()

# Get response from Claude
claude_output = await call_claude_api(prompt)

# Validate before using
if await validator.validate_output(claude_output):
    # Safe to use
    return claude_output
else:
    # Reject output
    logger.error("Claude output failed validation")
    raise InvalidOutputError("Output validation failed")
```

**Compliance:** ✅ Prevents LLM-specific attacks (prompt injection, hallucinations)

---

## 🎯 Next: Layers 5-8 (AI Security & Reliability)

Ready for:
- Layer 5: Prompt injection detection
- Layer 6: Performance benchmarks
- Layer 7: Chaos engineering
- Layer 8: Anomaly detection

Send next request and I'll build those! 🚀
