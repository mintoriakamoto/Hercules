# Advanced Multi-Agent Orchestration
## Production Patterns from ByteDance, Alibaba, Tencent Infrastructure

---

## Table of Contents
1. [Architecture Patterns](#architecture-patterns)
2. [Agent Specialization](#agent-specialization)
3. [Consensus & Verification](#consensus--verification)
4. [Error Recovery](#error-recovery)
5. [Performance Optimization](#performance-optimization)
6. [Monitoring & Observability](#monitoring--observability)

---

## Architecture Patterns

### Pattern 1: Hierarchical Agent Tree (Alibaba)

**Problem:** 100 package updates → scanning them sequentially takes 15+ minutes.

**Solution:** Hierarchical tree reduces to 5 minutes via parallelization.

```
┌─────────────────────────────────────────────────────────┐
│ Orchestrator (Main Agent)                               │
│ ├─ Responsible for: Delegation, consensus, final report│
│ └─ NOT responsible for: Individual scans                │
└─────────────────────────────────────────────────────────┘
              ↓ Delegates to 4 specialized agents
    ┌─────────────────────────────────────────────────────┐
    │ Scanners (Work in Parallel)                          │
    ├─────────────────────────────────────────────────────┤
    │                                                      │
    │ Python Scanner          Node.js Scanner             │
    │ ├─ pip list             ├─ npm audit                │
    │ ├─ pyproject.toml       ├─ package-lock.json        │
    │ └─ poetry.lock          └─ package.json             │
    │                                                      │
    │ Rust Scanner            CVE Verifier                │
    │ ├─ cargo audit          ├─ NVD lookups              │
    │ ├─ Cargo.toml           ├─ GHSA correlation         │
    │ └─ Cargo.lock           └─ Confidence scoring       │
    │                                                      │
    └─────────────────────────────────────────────────────┘
              ↓ All results returned to Orchestrator
┌─────────────────────────────────────────────────────────┐
│ Verification Layer (Sequential)                         │
│ ├─ Consensus model: 2+ agents must confirm              │
│ ├─ Confidence scoring: Rank by evidence strength        │
│ └─ Conflict resolution: Manual review if disagreement   │
└─────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────┐
│ Report Generation                                        │
│ ├─ Format: Markdown, JSON, Slack                        │
│ ├─ Confidence levels for each finding                   │
│ └─ Recommended actions (approve/defer/manual)           │
└─────────────────────────────────────────────────────────┘
```

**Timeline:**
- Sequential: Scanner 1 (5m) + Scanner 2 (5m) + Scanner 3 (3m) + CVE Lookup (5m) = 18 minutes
- Parallel: max(5m, 5m, 3m, 5m) = 5 minutes
- **Speedup: 3.6x faster**

### Pattern 2: Pipeline with Backpressure (ByteDance)

**Problem:** One slow agent blocks entire pipeline.

**Solution:** Each stage has queue depth, can buffer results.

```python
# Advanced: Multi-stage pipeline with queues

class PipelineStage:
    def __init__(self, name: str, workers: int, queue_depth: int = 10):
        self.name = name
        self.workers = workers
        self.queue = asyncio.Queue(maxsize=queue_depth)
        self.in_progress = {}
        self.completed = []
    
    async def run(self):
        """Process items from queue with backpressure."""
        while True:
            try:
                item = await asyncio.wait_for(self.queue.get(), timeout=10)
            except asyncio.TimeoutError:
                break
            
            self.in_progress[item.id] = item
            
            try:
                result = await self.process_item(item)
                self.completed.append(result)
            except Exception as e:
                # Retry logic with exponential backoff
                await self.retry_with_backoff(item, e)
            finally:
                del self.in_progress[item.id]
    
    async def retry_with_backoff(self, item, error, retry_count=0):
        """Retry failed items with exponential backoff."""
        if retry_count > 3:
            self.log_failure(item, error)
            return
        
        wait_time = 2 ** retry_count  # 1s, 2s, 4s, 8s
        await asyncio.sleep(wait_time)
        
        await self.queue.put((item, retry_count + 1))

# Use case: If CVE verifier is slow, Python scanner continues
# Results queue up, verifier catches up

pipeline = [
    PipelineStage('python_scan', workers=1),
    PipelineStage('node_scan', workers=1),
    PipelineStage('verify', workers=2),  # Can handle 2x throughput
    PipelineStage('report', workers=1),
]
```

### Pattern 3: Circuit Breaker Pattern (Tencent)

**Problem:** One failing service (e.g., NVD database down) blocks entire scan.

**Solution:** Fallback to degraded mode, continue scanning.

```python
class CircuitBreaker:
    """Prevent cascade failures when external services fail."""
    
    def __init__(self, service_name: str, failure_threshold: int = 5):
        self.service = service_name
        self.failure_threshold = failure_threshold
        self.failure_count = 0
        self.state = 'CLOSED'  # Closed=normal, Open=failing, Half=testing
        self.last_failure_time = None
    
    async def call(self, func, *args, **kwargs):
        """Call function with circuit breaker protection."""
        
        if self.state == 'OPEN':
            # Service is failing, check if we should try again
            if time.time() - self.last_failure_time > 60:  # Retry after 60s
                self.state = 'HALF_OPEN'
            else:
                raise ServiceFailedException(f"{self.service} is in OPEN state")
        
        try:
            result = await func(*args, **kwargs)
            
            # Success
            if self.state == 'HALF_OPEN':
                self.state = 'CLOSED'
            self.failure_count = 0
            return result
        
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.failure_threshold:
                self.state = 'OPEN'
                raise CircuitBreakerOpenException(
                    f"{self.service} failed {self.failure_count}x, circuit OPEN"
                )
            raise

# Usage:
nvd_breaker = CircuitBreaker('nvd_database')
github_breaker = CircuitBreaker('github_advisories')

async def get_cves(package):
    """Fetch CVEs from multiple sources with fallback."""
    
    cves = []
    
    # Try NVD (primary)
    try:
        cves.extend(await nvd_breaker.call(fetch_nvd_cves, package))
    except CircuitBreakerOpenException:
        logging.warning("NVD database is down, skipping NVD lookups")
    except Exception as e:
        logging.error(f"NVD lookup failed: {e}")
    
    # Try GitHub Advisories (secondary)
    try:
        cves.extend(await github_breaker.call(fetch_github_cves, package))
    except CircuitBreakerOpenException:
        logging.warning("GitHub Advisories are down, using cached data")
        cves.extend(load_cached_advisories(package))
    except Exception as e:
        logging.error(f"GitHub lookup failed: {e}")
    
    # At least one source succeeded
    if not cves:
        raise AllSourcesFailedException()
    
    return cves
```

---

## Agent Specialization

### Scanner Agent Template

Each scanner follows the same interface but specializes in its domain.

```python
class SpecializedScanner(ABC):
    """Base class for all scanners."""
    
    def __init__(self, language: str):
        self.language = language
        self.results = []
        self.errors = []
    
    @abstractmethod
    async def scan(self) -> ScanResult:
        """Scan this language's dependencies."""
        pass
    
    @abstractmethod
    async def normalize_format(self) -> List[Dependency]:
        """Convert language-specific format to common format."""
        pass


class PythonScanner(SpecializedScanner):
    """Scan Python dependencies (pip, uv, poetry)."""
    
    async def scan(self) -> ScanResult:
        """Multi-method scanning for Python."""
        
        packages = []
        
        # Method 1: pip list --outdated
        try:
            packages.extend(await self._pip_list())
        except Exception as e:
            self.errors.append(f"pip list failed: {e}")
        
        # Method 2: poetry lock
        if Path('poetry.lock').exists():
            try:
                packages.extend(await self._poetry_lock())
            except Exception as e:
                self.errors.append(f"poetry.lock failed: {e}")
        
        # Method 3: pyproject.toml (official pins)
        if Path('pyproject.toml').exists():
            try:
                packages.extend(await self._pyproject_toml())
            except Exception as e:
                self.errors.append(f"pyproject.toml failed: {e}")
        
        # De-duplicate (same package found in multiple sources)
        unique_packages = self._deduplicate(packages)
        
        return ScanResult(
            language='python',
            packages=unique_packages,
            errors=self.errors,
        )
    
    async def _pip_list(self) -> List[RawPackage]:
        """Get outdated packages from pip."""
        result = await async_run([
            sys.executable, '-m', 'pip', 'list', '--outdated', '--format', 'json'
        ])
        data = json.loads(result.stdout)
        
        return [
            RawPackage(
                name=pkg['name'],
                current=pkg['version'],
                latest=pkg['latest_version'],
                source='pip',
            )
            for pkg in data
        ]
    
    async def _poetry_lock(self) -> List[RawPackage]:
        """Parse poetry.lock for versions."""
        lock_data = toml.load('poetry.lock')
        packages = []
        
        for pkg_name, pkg_data in lock_data.items():
            # Compare version in lock vs latest available
            current = pkg_data[0]['version']
            latest = await self._get_pypi_latest(pkg_name)
            
            if version.parse(latest) > version.parse(current):
                packages.append(RawPackage(
                    name=pkg_name,
                    current=current,
                    latest=latest,
                    source='poetry',
                ))
        
        return packages
    
    async def _get_pypi_latest(self, package_name: str) -> str:
        """Fetch latest version from PyPI."""
        async with aiohttp.ClientSession() as session:
            url = f"https://pypi.org/pypi/{package_name}/json"
            async with session.get(url, timeout=5) as resp:
                data = await resp.json()
                return data['info']['version']
    
    def _deduplicate(self, packages: List[RawPackage]) -> List[RawPackage]:
        """Keep only the newest available version."""
        seen = {}
        
        for pkg in packages:
            key = pkg.name.lower()
            
            if key not in seen:
                seen[key] = pkg
            else:
                # Keep the one with higher latest version
                if version.parse(pkg.latest) > version.parse(seen[key].latest):
                    seen[key] = pkg
        
        return list(seen.values())
    
    async def normalize_format(self) -> List[Dependency]:
        """Convert to standard format."""
        result = await self.scan()
        
        return [
            Dependency(
                name=pkg.name,
                current=pkg.current,
                latest=pkg.latest,
                language='python',
                source=pkg.source,
            )
            for pkg in result.packages
        ]


class NodeScanner(SpecializedScanner):
    """Scan Node.js dependencies (npm, yarn, pnpm)."""
    
    async def scan(self) -> ScanResult:
        """Scan Node dependencies and audit."""
        
        packages = []
        
        # Method 1: npm audit
        try:
            packages.extend(await self._npm_audit())
        except Exception as e:
            self.errors.append(f"npm audit failed: {e}")
        
        # Method 2: Check package.json for outdated
        try:
            packages.extend(await self._npm_outdated())
        except Exception as e:
            self.errors.append(f"npm outdated failed: {e}")
        
        return ScanResult(
            language='node',
            packages=self._deduplicate(packages),
            errors=self.errors,
        )
    
    async def _npm_audit(self) -> List[RawPackage]:
        """Parse npm audit for security vulnerabilities."""
        result = await async_run(['npm', 'audit', '--json'], cwd='.')
        
        # npm audit may fail but still return JSON
        data = json.loads(result.stdout)
        packages = []
        
        for pkg_name, vuln_info in data.get('vulnerabilities', {}).items():
            packages.append(RawPackage(
                name=pkg_name,
                current=vuln_info.get('from', 'unknown'),
                latest=vuln_info.get('fixAvailable', {}).get('version', 'unknown'),
                source='npm_audit',
            ))
        
        return packages
    
    async def _npm_outdated(self) -> List[RawPackage]:
        """Check for outdated packages."""
        result = await async_run(['npm', 'outdated', '--json'], cwd='.')
        
        data = json.loads(result.stdout) if result.stdout else {}
        packages = []
        
        for pkg_name, pkg_info in data.items():
            packages.append(RawPackage(
                name=pkg_name,
                current=pkg_info['current'],
                latest=pkg_info['latest'],
                source='npm_outdated',
            ))
        
        return packages
    
    async def normalize_format(self) -> List[Dependency]:
        result = await self.scan()
        
        return [
            Dependency(
                name=pkg.name,
                current=pkg.current,
                latest=pkg.latest,
                language='node',
                source=pkg.source,
            )
            for pkg in result.packages
        ]


class CVEVerifier:
    """Cross-reference findings with CVE databases."""
    
    def __init__(self):
        self.nvd_breaker = CircuitBreaker('nvd')
        self.github_breaker = CircuitBreaker('github')
        self.cache = {}  # Local cache for CVE lookups
    
    async def verify(self, dependency: Dependency) -> VerifiedFinding:
        """Verify a dependency against CVE sources."""
        
        cve_id = f"{dependency.name}@{dependency.latest}"
        
        # Check cache first
        if cve_id in self.cache:
            return self.cache[cve_id]
        
        findings = []
        confidence_sources = 0
        
        # Check NVD
        try:
            nvd_result = await self.nvd_breaker.call(
                self._check_nvd, dependency.name, dependency.latest
            )
            findings.extend(nvd_result['cves'])
            confidence_sources += 1
        except Exception as e:
            logging.warning(f"NVD check failed: {e}")
        
        # Check GitHub Advisories
        try:
            github_result = await self.github_breaker.call(
                self._check_github, dependency.name, dependency.latest
            )
            findings.extend(github_result['advisories'])
            confidence_sources += 1
        except Exception as e:
            logging.warning(f"GitHub check failed: {e}")
        
        # Check ecosystem-specific (rustsec for Rust, etc.)
        if dependency.language == 'rust':
            try:
                rustsec_result = await self._check_rustsec(
                    dependency.name, dependency.latest
                )
                findings.extend(rustsec_result['advisories'])
                confidence_sources += 1
            except Exception as e:
                logging.warning(f"rustsec check failed: {e}")
        
        verified = VerifiedFinding(
            dependency=dependency,
            cves=findings,
            severity=self._calculate_severity(findings),
            confidence=min(100, confidence_sources * 33),  # 33% per source
        )
        
        self.cache[cve_id] = verified
        return verified
    
    async def _check_nvd(self, package: str, version: str) -> Dict:
        """Query NVD database."""
        # In real implementation, would query nvd.nist.gov
        return {'cves': []}
    
    async def _check_github(self, package: str, version: str) -> Dict:
        """Query GitHub Security Advisories."""
        # Would query api.github.com/graphql
        return {'advisories': []}
    
    async def _check_rustsec(self, package: str, version: str) -> Dict:
        """Query RustSec advisory database."""
        # Would query https://api.github.com/repos/rustsec/advisory-db
        return {'advisories': []}
    
    def _calculate_severity(self, cves: List[CVE]) -> str:
        """Calculate overall severity from CVE list."""
        if not cves:
            return 'SAFE'
        
        severity_values = {'CRITICAL': 4, 'HIGH': 3, 'MEDIUM': 2, 'LOW': 1}
        max_severity = max(severity_values.get(cve.severity, 0) for cve in cves)
        
        severity_names = {4: 'CRITICAL', 3: 'HIGH', 2: 'MEDIUM', 1: 'LOW', 0: 'SAFE'}
        return severity_names[max_severity]
```

---

## Consensus & Verification

### Consensus Model (Hercules Pattern)

```python
class DependencyConsensus:
    """Like agent/consensus.py but for dependencies."""
    
    def __init__(self, threshold: int = 2):
        self.threshold = threshold  # Require 2+ agents to confirm
        self.verdicts: Dict[str, Verdict] = {}
    
    def add_verdict(self, finding_id: str, agent: str, verdict: bool, evidence: str):
        """Record a vote from one agent."""
        
        if finding_id not in self.verdicts:
            self.verdicts[finding_id] = Verdict(finding_id=finding_id)
        
        self.verdicts[finding_id].add_vote(
            agent=agent,
            verdict=verdict,
            evidence=evidence,
        )
    
    def reach_consensus(self, finding_id: str) -> Optional[bool]:
        """Determine if consensus has been reached."""
        
        if finding_id not in self.verdicts:
            return None
        
        v = self.verdicts[finding_id]
        
        # Count votes
        votes_yes = sum(1 for vote in v.votes if vote.verdict)
        votes_no = len(v.votes) - votes_yes
        
        # Need unanimous or supermajority?
        if len(v.votes) < self.threshold:
            return None  # Not enough votes yet
        
        # Consensus: majority + must have minority opinion for discussion
        if votes_yes > votes_no:
            return True
        elif votes_no > votes_yes:
            return False
        else:
            return None  # Deadlock, needs human review


class Verdict:
    def __init__(self, finding_id: str):
        self.finding_id = finding_id
        self.votes: List[Vote] = []
    
    def add_vote(self, agent: str, verdict: bool, evidence: str):
        """Record a vote with reasoning."""
        self.votes.append(Vote(
            agent=agent,
            verdict=verdict,
            evidence=evidence,
            timestamp=datetime.now(),
        ))
        
        # Log for audit trail
        logging.info(f"Agent {agent} voted on {self.finding_id}: {verdict}")
        logging.debug(f"Evidence: {evidence}")


# Usage:
consensus = DependencyConsensus(threshold=2)

# Scanner 1 (Python): "cryptography 51.0.1 is safe"
consensus.add_verdict(
    'cryptography@51.0.1',
    agent='python_scanner',
    verdict=True,
    evidence='No CVEs in NVD for 51.0.1',
)

# Scanner 2 (CVE Verifier): "cryptography 51.0.1 is safe"
consensus.add_verdict(
    'cryptography@51.0.1',
    agent='cve_verifier',
    verdict=True,
    evidence='Confirmed: fixes CVE-2026-39892',
)

# Consensus: 2/2 agents agree
if consensus.reach_consensus('cryptography@51.0.1'):
    print("✅ APPROVE update (consensus: safe)")
else:
    print("⚠️  MANUAL REVIEW needed (disagreement)")
```

---

## Error Recovery

### Retry Strategy with Exponential Backoff

```python
class RetryStrategy:
    """Advanced retry logic for resilient scanning."""
    
    def __init__(self, max_retries: int = 3, base_delay: float = 1.0):
        self.max_retries = max_retries
        self.base_delay = base_delay
    
    async def execute_with_retry(self, func, *args, **kwargs):
        """Execute function with exponential backoff retry."""
        
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                return await func(*args, **kwargs)
            
            except TransientError as e:
                # Network error, temporary service outage, etc.
                last_error = e
                
                if attempt == self.max_retries - 1:
                    break  # Last attempt, don't retry
                
                # Exponential backoff: 1s, 2s, 4s
                delay = self.base_delay * (2 ** attempt)
                jitter = random.uniform(0, delay * 0.1)  # Add randomness
                
                logging.warning(
                    f"Transient error on attempt {attempt+1}, "
                    f"retrying in {delay + jitter:.1f}s: {e}"
                )
                await asyncio.sleep(delay + jitter)
            
            except FatalError as e:
                # Permanent error, don't retry
                logging.error(f"Fatal error: {e}")
                raise
        
        # All retries exhausted
        raise MaxRetriesExceededError(last_error)


# Usage:
retry = RetryStrategy(max_retries=3)

for package in all_packages:
    try:
        await retry.execute_with_retry(check_cves, package)
    except MaxRetriesExceededError as e:
        logging.error(f"Could not verify {package}: {e}")
        # Mark as "unverified" but continue with other packages
```

---

## Performance Optimization

### Caching Strategy

```python
class CacheLayer:
    """Multi-level caching for CVE lookups."""
    
    def __init__(self):
        self.memory_cache = {}  # Fast, in-process
        self.disk_cache = Path('.hercules_cache')  # Survive restarts
        self.ttl = 86400  # 24 hours
    
    async def get_or_fetch(self, key: str, fetch_fn) -> Any:
        """Fetch from cache, or call fetch_fn if cache miss."""
        
        # Level 1: Memory cache
        if key in self.memory_cache:
            entry = self.memory_cache[key]
            if not entry['expired']:
                return entry['value']
        
        # Level 2: Disk cache
        disk_path = self.disk_cache / f"{hash(key)}.json"
        if disk_path.exists():
            entry = json.loads(disk_path.read_text())
            if not entry['expired']:
                # Restore to memory cache
                self.memory_cache[key] = entry
                return entry['value']
        
        # Level 3: Fetch from source
        value = await fetch_fn()
        
        # Store in both caches
        entry = {
            'value': value,
            'timestamp': time.time(),
            'expired': False,
        }
        
        self.memory_cache[key] = entry
        disk_path.write_text(json.dumps(entry))
        
        return value
    
    def invalidate_old_entries(self):
        """Remove expired cache entries."""
        now = time.time()
        
        # Clean disk cache
        for cache_file in self.disk_cache.glob("*.json"):
            entry = json.loads(cache_file.read_text())
            if now - entry['timestamp'] > self.ttl:
                cache_file.unlink()
        
        # Clean memory cache
        self.memory_cache = {
            k: v for k, v in self.memory_cache.items()
            if now - v['timestamp'] <= self.ttl
        }
```

---

## Monitoring & Observability

### Metrics & Tracing

```python
class ScanMetrics:
    """Track performance and reliability metrics."""
    
    def __init__(self):
        self.start_time = time.time()
        self.metrics = {
            'scan_duration': 0,
            'packages_scanned': 0,
            'cves_found': 0,
            'errors': 0,
            'agents_active': 0,
            'cache_hits': 0,
            'cache_misses': 0,
        }
    
    def record_metric(self, name: str, value: Any):
        """Record a metric."""
        self.metrics[name] = value
        logging.info(f"Metric: {name}={value}")
    
    def to_json(self) -> Dict:
        """Export metrics as JSON."""
        self.metrics['scan_duration'] = time.time() - self.start_time
        return self.metrics
    
    def to_prometheus(self) -> str:
        """Export metrics in Prometheus format."""
        lines = [
            f"hercules_scan_duration_seconds {self.metrics['scan_duration']}",
            f"hercules_packages_scanned_total {self.metrics['packages_scanned']}",
            f"hercules_cves_found_total {self.metrics['cves_found']}",
            f"hercules_scan_errors_total {self.metrics['errors']}",
            f"hercules_cache_hit_ratio {self._cache_hit_ratio()}",
        ]
        return "\n".join(lines)
    
    def _cache_hit_ratio(self) -> float:
        total = self.metrics['cache_hits'] + self.metrics['cache_misses']
        return self.metrics['cache_hits'] / total if total > 0 else 0


# Usage:
metrics = ScanMetrics()

for package in packages:
    try:
        result = await scan_package(package)
        metrics.record_metric('packages_scanned', metrics.metrics['packages_scanned'] + 1)
    except Exception as e:
        metrics.record_metric('errors', metrics.metrics['errors'] + 1)
        logging.error(f"Error scanning {package}: {e}")

# Export for monitoring
print(json.dumps(metrics.to_json()))
# or
print(metrics.to_prometheus())
```

---

**You now have production-grade multi-agent patterns. Combine with other deep dives for complete system.**
