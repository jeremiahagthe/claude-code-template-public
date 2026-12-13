#!/usr/bin/env python3
"""Autoresearch eval script template.

Usage: python eval.py <target_file>
Must print a single number to stdout (higher = better).

Replace the scoring logic below with your own metric.
"""
import sys
from pathlib import Path


def score(content: str) -> float:
    """Score the target file content. Replace with your metric."""
    # Example: score based on content length proximity to target
    TARGET_LENGTH = 500  # words
    words = len(content.split())
    distance = abs(TARGET_LENGTH - words)
    # Convert distance to 0-100 score (closer to target = higher)
    return max(0, 100 - distance * 0.2)


def main():
    if len(sys.argv) < 2:
        print("Usage: python eval.py <target_file>", file=sys.stderr)
        sys.exit(1)

    target = Path(sys.argv[1])
    if not target.exists():
        print(f"Error: File not found: {target}", file=sys.stderr)
        sys.exit(1)

    content = target.read_text()
    result = score(content)
    print(f"{result:.1f}")


if __name__ == "__main__":
    main()
