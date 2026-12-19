#!/usr/bin/env python3
"""Check every SKILL.md in the repo: frontmatter, local references, and bundled scripts."""
import re
import subprocess
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
TICK_RE = re.compile(r"`((?:scripts|references|assets|templates|examples)/[^`\s*<>{}$]+)`")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def frontmatter(text):
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end < 0:
        return None
    fields, key = {}, None
    for line in text[4:end].splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            fields[key] = m.group(2).strip().strip("\"'")
        elif key and line.startswith((" ", "\t")):
            fields[key] = (fields[key] + " " + line.strip()).strip()
    return fields


def slug(heading):
    text = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return text.replace(" ", "-")


def anchor_ok(path, anchor):
    if not anchor or path.suffix != ".md":
        return True
    heads = re.findall(r"^#+\s+(.+?)\s*#*$", path.read_text(encoding="utf-8"), flags=re.M)
    return anchor in {slug(h) for h in heads}


def in_tree(path):
    return not any(part in SKIP_DIRS for part in path.parts)


def check(skill, root):
    errors = []
    text = skill.read_text(encoding="utf-8")
    fm = frontmatter(text)
    if fm is None:
        return [f"{skill}: missing YAML frontmatter"]
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not NAME_RE.match(name) or len(name) > 64:
        errors.append(f"{skill}: name {name!r} must be lowercase-hyphenated, at most 64 chars")
    if desc in ("", "|", ">") or len(desc) > 1024:
        errors.append(f"{skill}: description must be 1-1024 chars")
    base = skill.parent
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    refs = set(TICK_RE.findall(body))
    for target in LINK_RE.findall(body):
        if not re.match(r"^(https?:|mailto:|#)", target):
            refs.add(target)
    for ref in sorted(refs):
        rel, _, anchor = ref.partition("#")
        hits = [b / rel for b in (base, root) if (b / rel).exists()]
        if not hits:
            errors.append(f"{skill}: referenced path {rel} does not exist")
        elif not anchor_ok(hits[0], anchor):
            errors.append(f"{skill}: heading #{anchor} not found in {rel}")
    for script in sorted(base.rglob("*")):
        if not script.is_file() or not in_tree(script.relative_to(base)):
            continue
        if script.suffix == ".py":
            try:
                compile(script.read_bytes(), str(script), "exec")
            except (SyntaxError, ValueError) as exc:
                errors.append(f"{script}: {exc.__class__.__name__}: {exc}")
        elif script.suffix == ".sh":
            res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            if res.returncode:
                errors.append(f"{script}: {res.stderr.strip().splitlines()[-1]}")
    return errors


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    skills = [p for p in root.rglob("SKILL.md") if in_tree(p.relative_to(root))]
    if not skills:
        print("no SKILL.md found")
        return 1
    errors = [e for s in sorted(skills) for e in check(s, root)]
    for e in errors:
        print(e)
    print(f"{len(skills)} skill(s), {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
