import json
import subprocess
import sys
from packaging import version

# Get outdated packages
result = subprocess.run([sys.executable, '-m', 'pip', 'list', '--outdated', '--format', 'json'], 
                       capture_output=True, text=True)
outdated_data = json.loads(result.stdout) if result.returncode == 0 else []
outdated = {pkg['name'].lower(): pkg for pkg in outdated_data}

# Declared core dependencies from pyproject.toml
core_deps = {
    'openai': '2.54.0',
    'certifi': '2026.11.20',
    'python-dotenv': '1.2.4',
    'fire': '0.7.1',
    'httpx': '0.28.1',
    'rich': '15.0.0',
    'tenacity': '9.1.4',
    'pyyaml': '6.0.5',
    'ruamel.yaml': '0.19.1',
    'requests': '2.34.2',
    'jinja2': '3.1.6',
    'pydantic': '2.14.4',
    'prompt_toolkit': '3.0.53',
    'croniter': '8.0.0',
    'packaging': '26.4',
    'Markdown': '3.11.4',
    'PyJWT': '2.15.1',
    'urllib3': '2.7.0',  # >=2.7.0,<3
    'cryptography': '51.0.1',
    'psutil': '7.2.2',
    'websockets': '15.0.1',
    'pathspec': '1.1.1',
    'fastapi': '0.104.0',  # >=0.104.0,<1
    'uvicorn': '0.24.0',   # >=0.24.0,<1
    'python-multipart': '0.0.9',  # >=0.0.9,<1
    'Pillow': '13.0.0',
}

# Optional deps (sample of important ones)
optional_deps = {
    'anthropic': '0.125.0',
    'exa-py': '2.30.0',
    'firecrawl-py': '4.63.0',
    'fal-client': '1.1.1',
    'edge-tts': '7.4.2',
    'modal': '1.7.1',
    'daytona': '0.242.0',
    'python-telegram-bot': '22.8',
    'discord.py': '2.7.1',
    'aiohttp': '3.14.5',
    'slack-bolt': '1.31.2',
    'slack-sdk': '3.52.0',
    'mautrix': '0.21.2',
    'google-api-python-client': '2.204.1',
}

# Security notes
security_notes = {
    'requests': 'CVE-2026-25645 noted in pyproject.toml',
    'PyJWT': 'PYSEC-2026-175/177/178/179; GHSA-ffc3-869f-jxw9 (critical HMAC key confusion)',
    'urllib3': 'GHSA-mf9v-mfxr-j63j (decompression-bomb); GHSA-qccp-gfcp-xxvc (header leak)',
    'cryptography': 'CVE-2026-39892, CVE-2026-34073',
    'aiohttp': 'CVE-2026-34993(RCE), CVE-2026-47265, CVE-2026-34513/34518/34519/34520/34525',
    'starlette': 'CVE-2026-48710 (BadHost header)',
}

def check_package(name, pinned_version, dep_dict):
    """Check if a package is outdated."""
    pkg_key = name.lower()
    if pkg_key not in outdated:
        return None
    
    pkg = outdated[pkg_key]
    curr = pkg['version']
    latest = pkg['latest_version']
    
    # Determine update type
    curr_v = version.parse(curr)
    latest_v = version.parse(latest)
    
    if latest_v.major > curr_v.major:
        update_type = 'MAJOR'
    elif latest_v.minor > curr_v.minor:
        update_type = 'MINOR'
    else:
        update_type = 'PATCH'
    
    return {
        'package': name,
        'current': curr,
        'pinned': pinned_version,
        'latest': latest,
        'update_type': update_type,
        'security_note': security_notes.get(name, ''),
        'dependency_type': dep_dict
    }

print("=" * 80)
print("DEPENDENCY UPDATE CHECK REPORT")
print("=" * 80)
print()

print("CORE DEPENDENCIES (declared in pyproject.toml)")
print("-" * 80)
core_updates = []
for name, pinned in core_deps.items():
    result = check_package(name, pinned, 'core')
    if result:
        core_updates.append(result)

if core_updates:
    for update in sorted(core_updates, key=lambda x: 0 if 'RCE' in (x.get('security_note') or '') or 'critical' in (x.get('security_note') or '').lower() else 1):
        security = " [SECURITY: " + update['security_note'] + "]" if update['security_note'] else ""
        print(f"  {update['package']:25} {update['current']:15} → {update['latest']:15} ({update['update_type']}){security}")
else:
    print("  All core dependencies are up to date.")

print()
print("OPTIONAL DEPENDENCIES (sample)")
print("-" * 80)
optional_updates = []
for name, pinned in optional_deps.items():
    result = check_package(name, pinned, 'optional')
    if result:
        optional_updates.append(result)

if optional_updates:
    for update in sorted(optional_updates, key=lambda x: 0 if 'RCE' in (x.get('security_note') or '') or 'critical' in (x.get('security_note') or '').lower() else 1):
        security = " [SECURITY: " + update['security_note'] + "]" if update['security_note'] else ""
        print(f"  {update['package']:25} {update['current']:15} → {update['latest']:15} ({update['update_type']}){security}")
else:
    print("  All checked optional dependencies are up to date.")

print()
print("=" * 80)
print(f"Summary: {len(core_updates)} core updates, {len(optional_updates)} optional updates needed")
print("=" * 80)
