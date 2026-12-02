#!/usr/bin/env python3
"""Fail when a skill names a path that does not resolve, or does not have exactly one script allowlist.

Paths. Every SKILL.md and every file under a skill's references/ is scanned, code blocks included, for paths in
three forms, each resolved the way Claude reads it:
- `${CLAUDE_PLUGIN_ROOT}/...`: from the plugin root;
- `${CLAUDE_SKILL_DIR}/...`: from the skill's folder;
- a bare `references/...`, `scripts/...` or `reference/...`: from the skill's folder too, because Claude Code gives a
  loaded skill its folder as the base directory, and a relative path is read from there. A bare `reference/...` so
  points into the skill's folder, where no reference/ exists: the plugin's shared reference/ needs the plugin root.
  Another skill's file likewise needs `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/...`.
- a rooted `/skills/...`, `/scripts/...`, `/references/...` or `/reference/...`: a plugin path that lost its
  variable. It is read from the filesystem root, so it never resolves.
A path with a placeholder (`<name>`, `{tool}`, `*`, `...`) is a pattern, not a path, and is skipped.

Allowlists. A skill's script allowlist is a heading named "Allowed scripts" (`## Allowed scripts`, or
`### Allowed scripts` inside a `## Rules` block; any capitalization) followed by a bulleted list. Each SKILL.md has at
most one; a skill whose code blocks run a script has exactly one; and every script a code block runs (a path ending
in .py) is in it. Prose that names a script, a Gotchas line for one, is neither a list nor a run.

Usage: bin/construction-python dev/check_skill_text.py [repo root]
Exit 0 when clean; 1 with one line per finding.
"""
import re
import sys
from pathlib import Path

# Skills that have no allowlist, each with why.
EXEMPT = {
    "construction-guide": "the operating guide: its code blocks show how any skill reads files, and it loads "
                          "alongside the skill doing the work, whose allowlist governs",
    "project-setup": "runs no script: it reads the folder and writes a CLAUDE.md block",
}

_STOP = r"\s`'\"()<>\[\]|,;"
PLUGIN = re.compile(rf"\$\{{?CLAUDE_PLUGIN_ROOT\}}?/([^{_STOP}]+)")
SKILL_DIR = re.compile(rf"\$\{{?CLAUDE_SKILL_DIR\}}?/([^{_STOP}]+)")
BARE = re.compile(rf"(?<![\w./$}}{{~-])((?:references|scripts|reference)/[^{_STOP}]+)")
ROOTED = re.compile(rf"(?<=[`\"'(\s])(/(?:skills|scripts|references|reference)/[^{_STOP}]+)")
PLACEHOLDER = re.compile(r"[<>{}*]|\.\.\.")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ALLOWLIST = re.compile(r"^allowed scripts$", re.IGNORECASE)
FENCE = re.compile(r"^\s*(```|~~~)")


def _clean(token):
    return token.rstrip(".:")


def _paths(line):
    """(form, shown, relative path) for each path on a line."""
    out = []
    for m in PLUGIN.finditer(line):
        out.append(("plugin", "${CLAUDE_PLUGIN_ROOT}/" + _clean(m.group(1)), _clean(m.group(1))))
    for m in SKILL_DIR.finditer(line):
        out.append(("skill", "${CLAUDE_SKILL_DIR}/" + _clean(m.group(1)), _clean(m.group(1))))
    for m in BARE.finditer(line):
        out.append(("skill", _clean(m.group(1)), _clean(m.group(1))))
    for m in ROOTED.finditer(line):
        out.append(("rooted", _clean(m.group(1)), _clean(m.group(1))))
    return [p for p in out if not PLACEHOLDER.search(p[2])]


def _resolve(root, skill_dir, form, rel):
    if form == "rooted":
        return Path(rel)
    return (root if form == "plugin" else skill_dir) / rel


def _skill_files(root):
    for skill_md in sorted((root / "skills").glob("*/SKILL.md")):
        yield skill_md.parent, skill_md
        refs = skill_md.parent / "references"
        if refs.is_dir():
            for p in sorted(refs.rglob("*")):
                if p.is_file() and p.suffix in (".md", ".yaml", ".yml", ".json", ".txt"):
                    yield skill_md.parent, p


def path_findings(root):
    """(file, line number, path as written) for each path that does not resolve."""
    root = Path(root)
    found = []
    for skill_dir, f in _skill_files(root):
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            for form, shown, rel in _paths(line):
                if not _resolve(root, skill_dir, form, rel).exists():
                    found.append((f.relative_to(root).as_posix(), n, shown))
    return found


def _sections(text):
    """The allowlists (their script paths) and the scripts run in code blocks, as (form, shown, rel) tuples."""
    lists, runs = [], []
    current = None  # the allowlist being read, or None
    in_code = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_code = not in_code
            continue
        if in_code:
            runs += [p for p in _paths(line) if p[2].endswith(".py")]
            continue
        h = HEADING.match(line)
        if h and len(h.group(1)) >= 2:
            if ALLOWLIST.match(h.group(2)):
                current = []
                lists.append(current)
            else:
                current = None
            continue
        if current is not None and line.lstrip().startswith(("- ", "* ")):
            current += [p for p in _paths(line) if p[2].endswith(".py")]
    return lists, runs


def allowlist_findings(root):
    """(SKILL.md, why) for each skill without exactly one allowlist that covers what its code blocks run."""
    root = Path(root)
    found = []
    for skill_md in sorted((root / "skills").glob("*/SKILL.md")):
        name, skill_dir = skill_md.parent.name, skill_md.parent
        if name in EXEMPT:
            continue
        rel = skill_md.relative_to(root).as_posix()
        lists, runs = _sections(skill_md.read_text(encoding="utf-8", errors="replace"))
        if len(lists) > 1:
            found.append((rel, f"{len(lists)} allowlists (at most 1)"))
            continue
        if runs and not lists:
            found.append((rel, "runs scripts in its code blocks but has no Allowed scripts list"))
            continue
        if not lists:
            continue
        listed = {_resolve(root, skill_dir, form, r).resolve() for form, _, r in lists[0]}
        for form, shown, r in runs:
            if _resolve(root, skill_dir, form, r).resolve() not in listed:
                why = f"runs {shown}, which its Allowed scripts list leaves out"
                if (rel, why) not in found:
                    found.append((rel, why))
    return found


def main(argv=None):
    root = Path((argv or sys.argv[1:] or [Path(__file__).resolve().parents[1]])[0]).resolve()
    paths, lists = path_findings(root), allowlist_findings(root)
    for rel, n, shown in paths:
        print(f"{rel}:{n}: {shown} does not resolve")
    for rel, why in lists:
        print(f"{rel}: {why}")
    if paths or lists:
        print(f"FAIL: {len(paths)} path(s) that do not resolve, {len(lists)} allowlist problem(s)")
        return 1
    print("PASS: every path a skill names resolves, and each skill has one allowlist that covers what it runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
