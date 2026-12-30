#!/bin/bash
# Layer 11: SAST - Attack Code Analysis in Docs

echo "=== Layer 11: Security Doc Analysis ==="
echo "Scanning for executable attack examples..."

DANGEROUS_PATTERNS=("POC" "proof.of.concept" "exploit" "working.exploit" "execute.this")
FINDINGS=0

for pattern in "${DANGEROUS_PATTERNS[@]}"; do
    count=$(grep -ri "$pattern" docs/security/ 2>/dev/null | wc -l)
    if [ "$count" -gt 0 ]; then
        echo "WARNING: Found $count instances of '$pattern' in docs"
        ((FINDINGS++))
    fi
done

if [ "$FINDINGS" -eq 0 ]; then
    echo "✓ No dangerous attack code in security documentation"
else
    echo "⚠ $FINDINGS potential issues found - review before sharing"
fi
