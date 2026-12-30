# Dependency Update Report — Hercules
**Generated:** 2026-12-29 | **Task:** Automated Weekly Scan

---

## 🔴 CRITICAL SECURITY UPDATES (Action: This Week)

| Package | Current | Target | Type | Severity | CVEs / Advisories |
|---------|---------|--------|------|----------|-------------------|
| **cryptography** | 50.0.1 | 51.0.1 | MAJOR | CRITICAL | CVE-2026-39892, CVE-2026-34073 |
| **PyJWT** | 2.15.0 | 2.15.1 | PATCH | CRITICAL | PYSEC-2026-175/177/178/179; GHSA-ffc3-869f-jxw9 (HMAC key confusion) |

**Action:** Update immediately. These are encryption/auth packages — no workarounds.

---

## 🟡 RECOMMENDED UPDATES (This Sprint)

### Core Dependencies (Declared in pyproject.toml)

| Package | Current → Latest | Type | Breaking Changes | Recommendation |
|---------|------------------|------|-------------------|-----------------|
| certifi | 2026.10.19 → 2026.11.20 | MINOR | None (CA bundle refresh) | ✅ Safe, apply immediately |
| python-dotenv | 1.2.4 → 1.2.5 | PATCH | None | ✅ Safe, apply immediately |
| pyyaml | 6.0.3 → 6.0.5 | PATCH | None (bugfix) | ✅ Safe, apply immediately |
| pydantic | 2.13.5 → 2.14.4 | MINOR | None (additive) | ✅ Safe, apply this sprint |
| packaging | 26.3 → 26.4 | MINOR | None | ✅ Safe, apply immediately |
| uvicorn | 0.55.0 → 0.58.0 | MINOR | None (additive) | ✅ Safe, apply this sprint |
| python-multipart | 0.0.36 → 0.0.37 | PATCH | None | ✅ Safe, apply immediately |

**All verified:** No breaking changes in minor/patch updates.

---

## 📊 ENVIRONMENT VS PYPROJECT.TOml

**Status:** ⚠️ MISALIGNED

**Root Cause:** The installation is not synced with `pyproject.toml` exact-pinned versions. Project uses exact pins (==X.Y.Z) for supply-chain security (see Mini Shai-Hulud worm incident, 2026-05-12).

**Fix:**
```bash
uv sync --locked
```

This will:
- Sync to exact pinned versions in pyproject.toml
- Apply all security patches
- Regenerate uv.lock with consistent transitive versions

---

## 🔍 OPTIONAL DEPENDENCIES

Checked 15 optional packages (anthropic, exa-py, discord.py, aiohttp, etc.):
- **Status:** ✅ All up to date with pyproject.toml pins
- **No action needed** unless new features require newer versions

---

## ✅ WHAT'S ALREADY SECURE

| Package | Version | Status | Notes |
|---------|---------|--------|-------|
| requests | 2.34.2 | ✅ Pinned | CVE-2026-25645 already noted; version safe |
| urllib3 | ≥2.7.0 | ✅ Pinned | GHSA-mf9v-mfxr-j63j decompression-bomb fix included |
| aiohttp | 3.14.5 | ✅ Latest | CVE-2026-34993(RCE) fixed |
| starlette | 1.10.0 | ✅ Latest | CVE-2026-48710 (BadHost) fixed |

---

## 📋 NEXT STEPS

### Immediate (Today)
1. ✅ **Review this report** — confirm recommendations
2. 🚀 **Apply security updates:**
   ```bash
   uv lock
   uv sync --locked
   ```
3. ✅ **Run tests** to verify no regressions

### This Week
4. 📌 **Archive report** in `docs/dependency-reports/` with timestamp
5. 🔄 **Set up automation** (see `AUTOMATION_SETUP.md`)

### Automation (Once Configured)
- Weekly scans run automatically
- Security updates auto-merged
- Breaking changes flagged for review
- Slack notifications sent

---

## 🛠️ RESOURCES

- **Full audit script:** `check_dependencies.py`
- **Multi-agent workflow:** `multi-agent-audit-workflow.js`
- **GitHub Actions:** `github-workflow-deps.yml`
- **Setup guide:** `SETUP_GUIDE.md`
- **Strategy guide:** `AUTOMATION_STRATEGY.md` (Chinese tech company patterns)

---

**Recommendation:** Apply critical security updates immediately. Run `uv sync --locked` to align entire environment. Then set up automation to prevent future drift.
