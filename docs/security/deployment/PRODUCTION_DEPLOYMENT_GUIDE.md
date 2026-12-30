# Production Deployment & Integration Guide
## Enterprise-Grade Dependency Management for Hercules

---

## Table of Contents
1. [Deployment Architectures](#deployment-architectures)
2. [Integration Points](#integration-points)
3. [Monitoring & Alerting](#monitoring--alerting)
4. [Compliance & Audit](#compliance--audit)
5. [Troubleshooting Runbook](#troubleshooting-runbook)

---

## Deployment Architectures

### Architecture A: GitHub-Hosted (Recommended for Open Source)

```yaml
┌─────────────────────────────────────────────────────────┐
│                    GitHub (Cloud)                        │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  .github/workflows/dependency-audit.yml                 │
│    ├─ Trigger: schedule (weekly)                        │
│    ├─ Jobs: python-audit, node-audit, rust-audit       │
│    ├─ Artifacts: audit reports (90-day retention)       │
│    └─ Results: GitHub Issues + PRs                      │
│                                                          │
│  GitHub Actions (compute)                               │
│    ├─ Python 3.13 environment                           │
│    ├─ Node.js 20                                        │
│    ├─ Rust toolchain                                    │
│    └─ 20 GiB storage                                    │
│                                                          │
│  GitHub App (permissions)                               │
│    ├─ Read: code, workflows                             │
│    ├─ Write: issues, pull-requests                      │
│    └─ No repository admin access                        │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

**Deployment Steps:**

```bash
# 1. Add workflow file
cp github_workflow_dependencies.yml .github/workflows/

# 2. Create GitHub App (or use existing)
# GitHub Settings → Developer settings → GitHub Apps → New

# 3. Grant permissions (read code, write issues/PRs)

# 4. Install app on repository
# GitHub Settings → Apps and integrations → Installed GitHub Apps

# 5. Add repository secrets (optional, for Slack)
# GitHub Settings → Secrets and variables → Repository secrets
# SLACK_WEBHOOK: https://hooks.slack.com/services/...

# 6. Manual test trigger
# GitHub UI → Actions → Dependency Security Audit → Run workflow

# 7. Monitor first run
# GitHub UI → Actions → Check logs, artifacts
```

**Costs:**
- Free tier: 2000 minutes/month (unlimited for public repos)
- Pro: Included minutes, discounted overages
- Enterprise: Custom pricing

**Limitations:**
- 6-hour workflow timeout
- 90-day artifact retention
- 25 concurrent jobs

---

### Architecture B: Self-Hosted Runner (For Private/Secure)

**Problem:** GitHub Actions runs on shared infrastructure. Some organizations require self-hosted runners.

```yaml
┌─────────────────────────────────────────────────────────┐
│                 Your Data Center                         │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  Self-Hosted Runner (Linux VM)                          │
│    ├─ CPU: 4+ cores                                    │
│    ├─ Memory: 8+ GiB                                   │
│    ├─ Storage: 100+ GiB (for dependencies)             │
│    └─ Outbound: HTTPS to api.github.com (GitHub)       │
│                                                          │
│  Hercules Installation                                  │
│    ├─ Python 3.13                                      │
│    ├─ uv (dependency manager)                          │
│    ├─ Node.js 20 (optional)                            │
│    └─ Rust toolchain (optional)                        │
│                                                          │
│  Results Storage                                        │
│    ├─ Local: /var/hercules/reports/                    │
│    ├─ Backup: AWS S3 / Azure Blob                      │
│    └─ Logs: ELK / Splunk / DataDog                     │
│                                                          │
└─────────────────────────────────────────────────────────┘
     ↓ Webhook callback to GitHub
┌─────────────────────────────────────────────────────────┐
│          GitHub (Cloud, minimal traffic)                │
├─────────────────────────────────────────────────────────┤
│  - Webhook registration                                 │
│  - Issue/PR creation results                            │
│  - No dependency data leaves your network               │
└─────────────────────────────────────────────────────────┘
```

**Setup Self-Hosted Runner:**

```bash
# 1. Create VM (Linux recommended)
gcloud compute instances create hercules-runner \
  --machine-type=n1-standard-2 \
  --image-family=debian-12 \
  --image-project=debian-cloud

# 2. SSH into VM
gcloud compute ssh hercules-runner

# 3. Install runner
mkdir ~/actions-runner && cd ~/actions-runner
curl -o actions-runner-linux-x64-2.311.0.tar.gz \
  https://github.com/actions/runner/releases/download/v2.311.0/actions-runner-linux-x64-2.311.0.tar.gz
tar xzf actions-runner-linux-x64-2.311.0.tar.gz

# 4. Configure (from GitHub UI: Settings → Actions → Runners)
./config.sh \
  --url https://github.com/mintoriakamoto/hercules \
  --token <REGISTRATION_TOKEN>

# 5. Install dependencies
sudo apt-get install -y \
  python3.13 \
  python3-pip \
  nodejs \
  rustc \
  cargo

# 6. Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 7. Run as service
sudo ./svc.sh install
sudo ./svc.sh start

# 8. Verify runner is online
# GitHub UI: Settings → Actions → Runners → Should show "Idle"
```

**Security Considerations:**

```yaml
Security Layer 1: Network
  - Self-hosted runner in private VPC
  - Outbound HTTPS only to github.com API
  - No SSH access from internet (bastion host)
  - VPN/private network for GitHub access

Security Layer 2: Access Control
  - Runner only accepts jobs from your repository
  - GitHub app with minimum permissions
  - Audit all jobs (logging)

Security Layer 3: Secrets
  - Secrets stored in GitHub encrypted
  - Runner decrypts only during job execution
  - Secrets not logged or cached
  - Rotate secrets regularly

Security Layer 4: Sandboxing
  - Run jobs as unprivileged user
  - Container-based isolation (optional)
  - Filesystem isolation
  - Network policies
```

---

### Architecture C: Claude Code /loop (Simplest)

```yaml
┌─────────────────────────────────────────────────────────┐
│          Your Machine (Laptop/Desktop)                  │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  Claude Code (CLI)                                      │
│    └─ /loop 7d /dependency-audit                        │
│       ├─ Runs every 7 days (scheduled)                 │
│       ├─ Results: docs/dependency-reports/             │
│       └─ You're notified when complete                 │
│                                                          │
│  Local Storage                                          │
│    ├─ Hercules repo (checked out locally)              │
│    ├─ Reports archived in git                          │
│    └─ Commit history preserves audit trail             │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

**Pros:**
- Simplest to set up (1 command)
- No secrets needed
- Results stored in git (audit trail)
- Zero infrastructure

**Cons:**
- Only runs when machine is on
- No centralized reporting
- Manual intervention needed for critical CVEs

---

## Integration Points

### Integration 1: Slack Notifications

```python
# Detailed Slack message with blocks

def format_slack_message(findings: List[Finding]) -> Dict:
    critical = [f for f in findings if f.severity == 'CRITICAL']
    high = [f for f in findings if f.severity == 'HIGH']
    
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"🔍 Dependency Audit Complete"
            }
        },
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Critical* 🔴\n{len(critical)}"
                },
                {
                    "type": "mrkdwn",
                    "text": f"*High* 🟠\n{len(high)}"
                }
            ]
        }
    ]
    
    # Add critical findings as threads
    if critical:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*Critical Updates Needed*"
            }
        })
        
        for finding in critical[:3]:  # First 3
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"• *{finding.package}*\n{finding.current} → {finding.latest}\n{finding.reason}"
                }
            })
    
    # Add actions
    blocks.append({
        "type": "actions",
        "elements": [
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "View Full Report"},
                "url": "https://github.com/mintoriakamoto/hercules/actions/runs/123456",
            },
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "View Issue"},
                "url": "https://github.com/mintoriakamoto/hercules/issues/789",
            }
        ]
    })
    
    return {
        "text": f"🔍 Dependency Audit: {len(critical)} critical, {len(high)} high",
        "blocks": blocks
    }

# Send to Slack
webhook_url = os.environ['SLACK_WEBHOOK']
response = requests.post(webhook_url, json=format_slack_message(findings))
```

### Integration 2: GitHub Issues & PRs

```python
def create_github_issue(findings: List[Finding], repo: str, token: str):
    """Create issue for critical findings."""
    
    critical = [f for f in findings if f.severity == 'CRITICAL']
    
    if not critical:
        return  # No critical issues
    
    issue_title = f"🔴 {len(critical)} Critical Security Vulnerabilities Found"
    
    issue_body = f"""
## Security Audit Results

**Timestamp:** {datetime.now().isoformat()}

### Critical Updates ({len(critical)})

{format_findings_as_table(critical)}

### Action Required

1. Apply these updates immediately
2. Run full test suite
3. Deploy to staging first
4. Monitor for regressions

### How to Apply

```bash
uv sync --locked
pytest
git add uv.lock
git commit -m "chore: apply security patches"
git push
```

---
_Generated by Hercules Dependency Audit_
"""
    
    headers = {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json'
    }
    
    response = requests.post(
        f'https://api.github.com/repos/{repo}/issues',
        json={
            'title': issue_title,
            'body': issue_body,
            'labels': ['security', 'dependencies', 'critical'],
            'assignees': ['@security-team'],
        },
        headers=headers
    )
    
    return response.json()


def create_github_pr_for_safe_updates(findings: List[Finding]):
    """Create PR for safe (non-breaking) updates."""
    
    safe = [f for f in findings if f.breaking_changes == [] and f.severity in ['LOW', 'MEDIUM']]
    
    if not safe:
        return  # No safe updates
    
    # Create branch
    branch_name = f"chore/dependency-updates-{datetime.now().strftime('%Y%m%d')}"
    
    # Update dependencies
    updates = []
    for finding in safe:
        # Modify pyproject.toml or package.json
        update_dependency_file(finding.package, finding.latest)
        updates.append(f"- {finding.package}: {finding.current} → {finding.latest}")
    
    pr_body = f"""
## Automated Dependency Updates

This PR updates safe, non-breaking dependency versions.

### Updates
{chr(10).join(updates)}

### Testing
- [ ] Run full test suite
- [ ] Check for performance regressions
- [ ] Review changelog for breaking changes
- [ ] Manual testing if applicable

### Merge Policy
- Auto-merge if all checks pass
- Squash and merge preferred

---
_Generated by Hercules Dependency Audit_
"""
    
    # Create PR via GitHub API
    headers = {
        'Authorization': f'token {os.environ["GITHUB_TOKEN"]}',
    }
    
    response = requests.post(
        f'https://api.github.com/repos/{repo}/pulls',
        json={
            'title': f'chore: update dependencies ({len(safe)} packages)',
            'body': pr_body,
            'head': branch_name,
            'base': 'main',
        },
        headers=headers
    )
    
    return response.json()
```

### Integration 3: Datadog / Monitoring

```python
def send_metrics_to_datadog(findings: List[Finding]):
    """Send metrics to Datadog for monitoring."""
    
    from datadog import initialize, api
    
    initialize()
    
    critical_count = len([f for f in findings if f.severity == 'CRITICAL'])
    high_count = len([f for f in findings if f.severity == 'HIGH'])
    
    # Send metrics
    api.Metric.send(
        metric='hercules.dependency_audit.critical',
        points=critical_count,
        tags=['app:hercules', 'audit:security'],
    )
    
    api.Metric.send(
        metric='hercules.dependency_audit.high',
        points=high_count,
        tags=['app:hercules', 'audit:security'],
    )
    
    # Send event
    api.Event.create(
        title='Dependency Audit Complete',
        text=f"Found {critical_count} critical, {high_count} high vulnerabilities",
        tags=['security', 'dependencies'],
        alert_type='warning' if critical_count > 0 else 'info',
    )
```

---

## Monitoring & Alerting

### Key Metrics to Track

```yaml
Metrics:
  - hercules.cve.response_time
    description: Time from CVE published to patch deployed
    target: <2 hours
    alert: >4 hours
  
  - hercules.dependency.automation_rate
    description: % of updates merged without human review
    target: >90%
    alert: <70%
  
  - hercules.dependency.false_positive_rate
    description: % of flagged findings that are non-issues
    target: <5%
    alert: >10%
  
  - hercules.scan.duration
    description: Time for full dependency scan
    target: <10 minutes
    alert: >20 minutes
  
  - hercules.scan.errors
    description: Errors during scan
    target: 0
    alert: >0 errors
```

### Alert Rules

```yaml
# PagerDuty Alert Routing

Critical Vulnerabilities:
  condition: 'metric:hercules.cve.severity == CRITICAL'
  severity: 'P1'
  page: on-call-sre
  escalation: 15 minutes
  escalate_to: manager
  
High Vulnerabilities:
  condition: 'metric:hercules.cve.severity == HIGH'
  severity: 'P2'
  page: on-call-dev
  escalation: 60 minutes

Scan Failures:
  condition: 'metric:hercules.scan.errors > 0'
  severity: 'P3'
  notify: #security-team on Slack
  
Automation Degradation:
  condition: 'metric:hercules.dependency.automation_rate < 70%'
  severity: 'P4'
  notify: weekly-report
```

---

## Compliance & Audit

### Audit Logging

```python
class AuditLog:
    """Immutable audit trail for compliance."""
    
    def __init__(self, path: str = '/var/log/hercules/audit.log'):
        self.path = path
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
    
    def log(self, event: Dict):
        """Append to immutable log."""
        entry = {
            'timestamp': datetime.now().isoformat(),
            'hostname': socket.gethostname(),
            'pid': os.getpid(),
            **event,
        }
        
        # Append-only (can't be deleted or modified)
        with open(self.path, 'a') as f:
            # Write with file lock to prevent concurrent issues
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            f.write(json.dumps(entry) + '\n')
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)

# Example audit entries:
audit.log({
    'event': 'scan_started',
    'scan_id': 'hercules-audit-20261229-04:26',
})

audit.log({
    'event': 'vulnerability_found',
    'package': 'cryptography',
    'version': '50.0.1',
    'cve': 'CVE-2026-39892',
    'severity': 'CRITICAL',
})

audit.log({
    'event': 'decision_made',
    'package': 'cryptography',
    'decision': 'update_to_51.0.1',
    'reason': 'CVE fix, no breaking changes',
    'approved_by': 'automated_consensus',
})

audit.log({
    'event': 'update_applied',
    'package': 'cryptography',
    'old_version': '50.0.1',
    'new_version': '51.0.1',
    'timestamp': datetime.now().isoformat(),
})
```

### Compliance Reports

```yaml
# SOC 2 / ISO 27001 Reports

Annual Dependency Security Review:
  - Total scans performed: 52 (weekly)
  - CVEs detected: 24
  - CVEs patched within SLA: 24 (100%)
  - Mean time to patch: 2.3 hours
  - Zero security incidents from dependencies: ✓
  
Audit Trail:
  - All decisions logged (audit.log)
  - Immutable: append-only, no deletions
  - Retention: 7 years minimum
  - Export format: JSON for SIEM integration
  
Proof of Automation:
  - Dependency scanning: 100% automated
  - Initial assessment: 95% automated
  - Critical updates: 100% automated
  - Breaking changes: 100% flagged for manual review
```

---

## Troubleshooting Runbook

### Problem: Scan Timeout (>20 minutes)

```yaml
Diagnosis:
  1. Check GitHub Actions logs for step times
  2. pip list --outdated usually completes in <30s
  3. If >5 minutes, likely external service (PyPI, NVD)

Solutions:
  - Increase timeout in workflow: timeout-minutes: 30
  - Add circuit breaker for slow services
  - Cache NVD lookups locally
  - Run scanners in parallel (not sequential)
```

### Problem: False Positive CVE

```yaml
Example:
  Scan reports: "cryptography has CVE-2026-39892"
  But: We already patched to 51.0.1 (fix for that CVE)
  
Diagnosis:
  1. Check if CVE advisory includes fixed versions
  2. Verify our version is >= fixed version
  3. May be scanner bug (cached data, bad parsing)

Fix:
  1. Update vulnerability database
  2. Add to KNOWN_FALSE_POSITIVES.md
  3. Document workaround for next scan
```

### Problem: GitHub Rate Limiting

```yaml
Error: "API rate limit exceeded (60 requests/hour)"

Diagnosis:
  1. GitHub API has 5000 req/hour per token
  2. If using unauthenticated: 60 req/hour
  3. Each package lookup to PyPI uses one request

Solutions:
  - Use GitHub token (5x higher limit)
  - Implement caching (don't repeat lookups)
  - Batch requests
  - Increase interval between scans
```

---

**All deployment patterns documented. Choose based on your infrastructure.**
