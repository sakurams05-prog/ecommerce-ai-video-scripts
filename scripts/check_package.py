#!/usr/bin/env python3
"""Check the public source package using only the Python standard library.

Does not access the network, read credentials, or print matching secret values.
"""

import json
import re
import sys
from pathlib import Path


EXPECTED = {
    "SKILL.md", "README.md", "LICENSE", ".gitignore", "CHANGELOG.md",
    "references/product-grounding.md",
    "references/content-directions.md",
    "references/storyboard-review.md",
    "templates/product-brief.md", "templates/script.md",
    "examples/demo-input.md", "examples/demo-output.md",
    "scripts/check_package.py",
}

# Checks are heuristics. Keep publishing review separate from a passing scan.
PATTERNS = {
    "local absolute path": r"/(?:Users|home)/[^\s/]+/|[A-Za-z]:\\(?:Users|Documents)\\",
    "business platform link": r"(?i)https?://(?:[^\s/]+\.)?(?:feishu\.cn|larksuite\.com|oceanengine\.com|dingtalk\.com|docs\.qq\.com|mp\.weixin\.qq\.com|jinritemai\.com|xiaohongshu\.com)(?=[:/\s)\]]|$)",
    "GitHub credential": r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})",
    "cloud access key": r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "private key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "credential assignment": r"(?i)(?:access_token|refresh_token|client_secret|api_key)\s*[:=]\s*[\"\'][^\"\'\s]{12,}",
    "email address": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
}


def scalar(raw):
    """Parse the scalar forms used here, not arbitrary YAML constructs."""
    raw = raw.strip()
    if raw.startswith('"'):
        return json.loads(raw)
    if raw.startswith("'"):
        if len(raw) < 2 or not raw.endswith("'"):
            raise ValueError("unclosed single-quoted scalar")
        return raw[1:-1].replace("''", "'")
    return raw


def entry_fields(frontmatter):
    """Read required scalar fields; support indented literal/folded descriptions.

    Full YAML syntax is deliberately outside this dependency-free checker.
    """
    fields = {}
    lines = frontmatter.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(name|description|license):[ \t]*(.*)$", line)
        if not match:
            continue
        key, raw = match.groups()
        if key in fields:
            raise ValueError("duplicate required field")
        if re.fullmatch(r"[>|][+-]?", raw.strip()):
            parts = []
            for following in lines[index + 1:]:
                if following.strip() and not following.startswith((" ", "\t")):
                    break
                parts.append(following.strip())
            fields[key] = (" " if raw.strip().startswith(">") else "\n").join(parts).strip()
        else:
            fields[key] = scalar(raw)
    return fields


def check(root):
    problems = []
    actual = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if ".git" in path.relative_to(root).parts or "__pycache__" in path.relative_to(root).parts:
            continue
        if path.is_symlink():
            problems.append(f"{rel}: symlink is not permitted in the public package")
            continue
        if path.is_file():
            actual.add(rel)
    for rel in sorted(EXPECTED - actual):
        problems.append(f"{rel}: missing file")
    for rel in sorted(actual - EXPECTED):
        problems.append(f"{rel}: unexpected file; review before publishing")

    for rel in sorted(actual & EXPECTED):
        path = root / rel
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            problems.append(f"{rel}: unreadable or non-text content")
            continue
        for label, pattern in PATTERNS.items():
            for number, line in enumerate(content.splitlines(), 1):
                if re.search(pattern, line):
                    problems.append(f"{rel}:{number}: possible {label}")
        if rel.endswith(".md"):
            for target in re.findall(r"\]\(([^)]+)\)", content):
                if "://" in target or target.startswith("#"):
                    continue
                try:
                    target_path = (path.parent / target.split("#", 1)[0]).resolve()
                except (OSError, RuntimeError):
                    problems.append(f"{rel}: link cannot be resolved")
                    continue
                if not target_path.is_relative_to(root.resolve()):
                    problems.append(f"{rel}: link leaves the package")
                elif not target_path.is_file():
                    problems.append(f"{rel}: broken relative link")

    entry = root / "SKILL.md"
    if entry.is_file():
        try:
            content = entry.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            return problems, len(actual)
        match = re.match(r"\A---\n(.*?)\n---\n", content, re.S)
        if not match:
            problems.append("SKILL.md: missing frontmatter")
        else:
            try:
                fields = entry_fields(match[1])
            except (ValueError, TypeError):
                problems.append("SKILL.md: malformed or unsupported required fields")
                fields = {}
            if fields.get("name") != "ecommerce-video-scripts":
                problems.append("SKILL.md: unexpected skill name")
            if not isinstance(fields.get("description"), str) or not 1 <= len(fields["description"].strip()) <= 1024:
                problems.append("SKILL.md: invalid description")
            if fields.get("license") != "MIT":
                problems.append("SKILL.md: unexpected license")
    return problems, len(actual)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    problems, count = check(root)
    if problems:
        print("Public package check FAILED:")
        for problem in problems:
            print("- " + problem)
        sys.exit(1)
    print(f"Public package check passed: {count} expected text files, links and heuristic privacy checks.")
    print("This is a source check, not behavioral or finished-video validation.")
