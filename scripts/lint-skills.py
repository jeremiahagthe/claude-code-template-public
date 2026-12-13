#!/usr/bin/env python3
"""Lint the skills in skills/ against the Agent Skills spec and Claude Code's skill docs.

Usage: python3 scripts/lint-skills.py [skill-name ...]
Exit code 1 when any ERROR is found. Standard library only.

Sources for the rules:
  https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices
  https://code.claude.com/docs/en/skills
"""
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills")
DESC_MAX = 1024            # Agent Skills spec: description max length
LISTING_MAX = 1536         # Claude Code: description + when_to_use truncated here
BODY_MAX = 500             # best-practices: keep SKILL.md body under 500 lines
BODY_TARGET = 250          # this template's own target
REF_TOC_MIN = 100          # reference files longer than this need a table of contents
WHEN_RE = re.compile(r"\b(use (it |this )?(when|for|before|after|to)|when (the user|someone|you|asked)|triggers? on|run (it )?when)\b", re.I)
REF_RE = re.compile(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)|`(\$\{CLAUDE_SKILL_DIR\}/[\w./-]+\.(?:md|py|js|ts|sh|json|yaml|yml|txt)|[\w.-]+/[\w./-]+\.(?:md|py|js|ts|sh|json|yaml|yml|txt))`")


def parse_frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None, text
    fm, key = {}, None
    for line in m.group(1).split("\n"):
        km = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if km:
            key, val = km.group(1), km.group(2).strip()
            fm[key] = "" if val in (">", "|", ">-", "|-") else val.strip("\"'")
        elif key and re.match(r"^\s+-\s+", line):
            fm[key] = (fm[key] + ", " if fm[key] else "") + re.sub(r"^\s+-\s+", "", line).strip("\"'")
        elif key and line.startswith((" ", "\t")):
            fm[key] = (fm[key] + " " + line.strip()).strip()
    return fm, text[m.end():]


def split_tools(value):
    """Split an allowed-tools string on commas/spaces that are outside parentheses."""
    tools, depth, cur = [], 0, ""
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if depth == 0 and ch in ", ":
            if cur.strip():
                tools.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        tools.append(cur.strip())
    return tools


def lint_skill(name):
    errors, warnings = [], []
    sdir = os.path.join(ROOT, name)
    path = os.path.join(sdir, "SKILL.md")
    if not os.path.isfile(path):
        return [f"no SKILL.md"], []
    text = open(path, encoding="utf-8").read()
    fm, body = parse_frontmatter(text)
    if fm is None:
        return ["no YAML frontmatter"], []

    raw_fm = re.match(r"^---\n(.*?)\n---\n", text, re.S).group(1)
    for line in raw_fm.split("\n"):
        km = re.match(r"^([A-Za-z_-]+):\s+([^\s\"'>|\[{].*)$", line)
        if km and ": " in km.group(2):
            errors.append(f"frontmatter '{km.group(1)}' is unquoted and contains ': ' (invalid YAML) — wrap it in quotes")
    if fm.get("name", name) != name:
        errors.append(f"frontmatter name '{fm.get('name')}' != folder '{name}'")
    desc = fm.get("description", "")
    if not desc:
        errors.append("description missing")
    if len(desc) > DESC_MAX:
        errors.append(f"description {len(desc)} chars > {DESC_MAX}")
    if len(desc) + len(fm.get("when_to_use", "")) > LISTING_MAX:
        errors.append(f"description + when_to_use > {LISTING_MAX} chars (truncated in listing)")
    if re.search(r"[<>]", desc + fm.get("when_to_use", "")):
        errors.append("'<' or '>' in description/when_to_use (shown escaped; use [placeholder])")
    if desc and not WHEN_RE.search(desc + " " + fm.get("when_to_use", "")) and fm.get("disable-model-invocation") != "true":
        warnings.append("description has no 'Use when …' clause")

    for tool in split_tools(fm.get("allowed-tools", "")):
        if tool in ("Bash", "PowerShell") or tool in ("Bash(*)", "Bash(*:*)"):
            errors.append(f"allowed-tools pre-approves unrestricted {tool}; scope it, e.g. Bash(ffmpeg *)")

    body_lines = body.count("\n")
    if body_lines > BODY_MAX:
        errors.append(f"SKILL.md body {body_lines} lines > {BODY_MAX}")
    elif body_lines > BODY_TARGET:
        warnings.append(f"SKILL.md body {body_lines} lines > target {BODY_TARGET}")

    for fname in sorted(os.listdir(sdir)):
        if fname == "README.md":
            warnings.append("README.md inside the skill folder (Agent Skills spec: keep it out)")

    # every text file in the skill: hardcoded install paths and broken relative references
    for dirpath, _, files in os.walk(sdir):
        if "node_modules" in dirpath:
            continue
        for fname in files:
            if not fname.endswith((".md", ".json", ".js", ".ts", ".py", ".sh")):
                continue
            fpath = os.path.join(dirpath, fname)
            rel = os.path.relpath(fpath, sdir)
            content = open(fpath, encoding="utf-8", errors="replace").read()
            if "~/.claude/skills/" in content or "$HOME/.claude/skills/" in content:
                errors.append(f"{rel}: hardcoded ~/.claude/skills/ path (use ${{CLAUDE_SKILL_DIR}})")
            if fname.endswith(".md") and not rel.startswith("template/"):  # template/ is a project scaffold
                seen = set()
                for m in REF_RE.finditer(content):
                    linked = m.group(1) is not None
                    ref = (m.group(1) or m.group(2)).split("#")[0]
                    if not ref or "*" in ref or "[" in ref or ref in seen:
                        continue
                    seen.add(ref)
                    in_skill = ref.startswith("${CLAUDE_SKILL_DIR}/")
                    ref = ref.replace("${CLAUDE_SKILL_DIR}/", "")
                    if not in_skill:
                        if ref.startswith(("http", "/", "~", "$", "./", "../")):
                            continue
                        # a backticked path is a skill file only if its first folder exists in the skill;
                        # otherwise it names a file in the user's project (src/…, video-work/…)
                        if not linked and not os.path.isdir(os.path.join(sdir, ref.split("/")[0])) \
                                and not os.path.isdir(os.path.join(dirpath, ref.split("/")[0])):
                            continue
                    candidates = [os.path.join(dirpath, ref), os.path.join(sdir, ref)]
                    if not any(os.path.exists(c) for c in candidates):
                        errors.append(f"{rel}: reference '{ref}' not found")
                pointers = set()
                for line in content.split("\n"):
                    if "if installed" in line:
                        continue
                    pointers |= set(re.findall(r"`([a-z0-9][a-z0-9-]+)` skill\b", line))
                    # routing lists: "- **Motion** … → `animate`"
                    if line.lstrip().startswith(("- ", "* ", "| ", "→")) and ("**" in line or line.lstrip().startswith("→")):
                        pointers |= set(re.findall(r"(?:→|->)\s*`([a-z0-9][a-z0-9-]+)`", line))
                for other in pointers:
                    if other != name and not os.path.isdir(os.path.join(ROOT, other)):
                        warnings.append(f"{rel}: points to skill '{other}', which this repo doesn't ship (say 'if installed')")
                if rel != "SKILL.md" and content.count("\n") > REF_TOC_MIN:
                    head = "\n".join(content.split("\n")[:40]).lower()
                    if "contents" not in head and len(re.findall(r"^\s*[-*\d.]+\s*\[", head, re.M)) < 3:
                        warnings.append(f"{rel}: {content.count(chr(10))} lines, no table of contents near the top")
    return errors, warnings


def main():
    names = sys.argv[1:] or sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)))
    total_err = 0
    for name in names:
        errors, warnings = lint_skill(name)
        total_err += len(errors)
        for e in errors:
            print(f"ERROR   {name}: {e}")
        for w in warnings:
            print(f"warning {name}: {w}")
    print(f"\n{len(names)} skills, {total_err} errors")
    sys.exit(1 if total_err else 0)


if __name__ == "__main__":
    main()
