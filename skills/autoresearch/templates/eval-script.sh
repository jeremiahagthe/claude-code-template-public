#!/bin/bash
# Autoresearch eval script template
# Usage: ./eval.sh <target_file>
# Must output a single number to stdout (higher = better)
#
# Replace the scoring logic below with your own metric.
# Examples:
#   - Word count proximity to target: abs(target - actual)
#   - Readability score (flesch-kincaid)
#   - grep -c for required patterns
#   - External tool output (pylint, eslint, etc.)

TARGET="$1"

if [ -z "$TARGET" ]; then
    echo "Usage: $0 <target_file>" >&2
    exit 1
fi

if [ ! -f "$TARGET" ]; then
    echo "Error: File not found: $TARGET" >&2
    exit 1
fi

# === REPLACE THIS SECTION WITH YOUR SCORING LOGIC ===

# Example: Score based on how many required keywords are present
KEYWORDS=("important" "keyword" "here")
SCORE=0
TOTAL=${#KEYWORDS[@]}

for kw in "${KEYWORDS[@]}"; do
    if grep -qi "$kw" "$TARGET"; then
        SCORE=$((SCORE + 1))
    fi
done

# Normalize to 0-100
echo "scale=1; $SCORE * 100 / $TOTAL" | bc

# === END SCORING LOGIC ===
