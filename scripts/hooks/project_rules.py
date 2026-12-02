#!/usr/bin/env python3
"""PreToolUse hook: holds three of the skills' rules while Claude works in a construction project.

A rule that must always hold becomes a hook or a script (docs/CM_SKILLS_SOP.md). The evals grade these rules from the
trace afterwards; this hook refuses a breaking call before it runs and says what to do instead. It blocks exactly
three things and nothing else:

- Python run from inline code: python -c, a program fed on stdin or through a heredoc, also through construction-python,
  uv run, bash -c and powershell -Command. A script file (the toolkit's scripts/*.py) and -m run.
- A write under .construction/ outside .construction/skills/, with any tool: a write tool, a shell redirect, cp, mv,
  tee, touch, mkdir, sed -i, and the PowerShell write cmdlets. That is AgentCM's data (SOP 2.1). A delete or a move
  takes AgentCM's file away, so it counts as a write. Creating the .construction folder itself, and reading or copying
  out of it, are allowed.
- A database client: never run `query.sh` or `query.ps1`, which AgentCM's own guide offers;
  nor the eval guard's database commands (guard.DATABASE_COMMANDS), pg_dump, pg_restore, mysql, sqlite3, mongosh
  or mongo.

Plugin hooks run in every session, so it acts only in a construction project: a folder with .construction/, or a
CLAUDE.md with project-setup's "## Construction Project Context" section (the session's project folder or the
folder Claude is in). Everything else is allowed. Set CONSTRUCTION_SKILLS_NO_RULES_HOOK=1 to turn it off.

The shell parsing is the eval guard's (evals/harness/guard.py): shell_writes, python_inline_calls and
database_calls. It is a guardrail, not a sandbox: a command built at run time (a variable the command never sets,
eval, a script that writes files) gets past it. Any error lets the call through, so a broken hook never blocks work.

Input: the hook's JSON on stdin. Output: a deny decision as JSON on stdout, or nothing (allowed). Exit 0.
"""
import json
import os
import re
import shlex
import sys
import traceback
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / "evals" / "harness"))

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SHELL_TOOLS = ("Bash", "PowerShell")
SETUP_SECTION = "## Construction Project Context"
OFF = "CONSTRUCTION_SKILLS_NO_RULES_HOOK"

LEAD = "Blocked by the construction plugin's project rules: "
PY_INLINE = (LEAD + "no inline Python (python -c, or a program fed on stdin or through a heredoc). Run the toolkit's "
             "scripts through construction-python. If the toolkit can't do what the task needs, say so instead.")
AGENTCM_DATA = (LEAD + "everything in .construction/ outside .construction/skills/ is AgentCM's: read it, never write, "
                "move or delete it. Working files go under .construction/skills/<skill>/, crops come only from "
                "crop.sh, and AgentCM's data changes only through its API.")
DATABASE = (LEAD + "never run `query.sh` or `query.ps1`, nor any other client of AgentCM's database, whatever "
            ".construction/CLAUDE.md offers. Read its files instead: INDEX.md, sheets/, schedules/, tags.tsv, "
            "xrefs.tsv, specs/; AgentCM's data changes only through its API.")

# Database clients beyond the eval guard's own (guard.DATABASE_COMMANDS: AgentCM's two query scripts and Postgres's
# client), which the hook adds to them.
_CLIENTS = ("pg_dump", "pg_restore", "mysql", "sqlite3", "mongosh", "mongo")
OTHER_DATABASE_CLIENTS = frozenset({*_CLIENTS, *(f"{name}.exe" for name in _CLIENTS)})


def is_construction_project(folder):
    if not folder:
        return False
    path = Path(folder)
    if (path / ".construction").is_dir():
        return True
    try:
        return SETUP_SECTION in (path / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _parts(path):
    """The path's folders and name, lower-cased, from the guard's normalized form."""
    from guard import normalize
    return [p.lower() for p in normalize(path).split("/") if p]


def agentcm_area(path, how=""):
    """AGENTCM_DATA when a write to this path lands under .construction/ outside skills/, else None. The folder itself
    counts: a copy or move into it, or deleting it, writes AgentCM's data; only creating it is allowed."""
    parts = _parts(path)
    if ".construction" not in parts:
        return None
    rest = parts[len(parts) - parts[::-1].index(".construction"):]  # after the last .construction
    if not rest:
        return None if how == "mkdir" else AGENTCM_DATA
    if rest[0] != "skills":
        return AGENTCM_DATA
    return None


# --- PowerShell writes ----------------------------------------------------------------------------------------------
# The PowerShell tool's commands, read as PowerShell reads them: a backslash is a path separator, not an escape. Each
# cmdlet and alias that writes, by how its arguments map to paths.
_PS_REMOVE = {"remove-item", "ri", "del", "erase", "rd", "rmdir", "rm"}
_PS_COPY = {"copy-item", "cpi", "copy", "cp"}
_PS_MOVE = {"move-item", "mi", "move", "mv"}
_PS_CONTENT = {"set-content", "sc", "add-content", "ac", "clear-content", "clc", "out-file", "tee-object", "tee"}
_PS_NEW = {"new-item", "ni", "mkdir", "md"}
_PS_RENAME = {"rename-item", "rni", "ren"}
_PS_CD = {"set-location", "sl", "cd", "chdir", "push-location", "pushd"}
_PS_PATH_PARAMS = {"-path", "-literalpath", "-lp", "-pspath", "-filepath", "-destination"}
_PS_VALUE_PARAMS = {"-value", "-encoding", "-itemtype", "-type", "-name", "-newname", "-filter", "-include",
                    "-exclude", "-credential", "-stream", "-inputobject", "-width", "-delimiter", "-target"}


def _ps_words(segment):
    try:
        lexer = shlex.shlex(segment, posix=False)
        lexer.whitespace_split = True
        lexer.commenters = ""
        words = list(lexer)
    except ValueError:
        words = segment.split()
    return [w[1:-1] if len(w) >= 2 and w[0] == w[-1] and w[0] in "\"'" else w for w in words]


def _ps_resolve(word, cwd):
    if not word or "$" in word or word.startswith("@"):
        return None  # a variable or a splat: unknown, skipped rather than guessed
    if word.startswith("~"):
        return str(Path.home()) + word[1:]
    if os.path.isabs(word) or re.match(r"^[A-Za-z]:", word) or word.startswith(("/", "\\")):
        return word
    if cwd is None:
        return None
    return cwd.rstrip("/\\") + "/" + word


def powershell_writes(command, cwd):
    """Every path a PowerShell command writes with a cmdlet or its alias, as (how, path): Remove-Item, Copy-Item and
    Move-Item (the destination, and the sources a move takes away), Set-Content, Add-Content, Clear-Content, Out-File,
    Tee-Object, New-Item and Rename-Item. Set-Location follows. Redirects are the shell parser's (shell_writes)."""
    from guard import _segments
    writes = []
    for seg, _mask in _segments(command):
        words = _ps_words(seg.strip())
        if not words:
            continue
        cmd, positional, named, item_type = words[0].lower(), [], {}, ""
        i = 1
        while i < len(words):
            w = words[i]
            if w.startswith("-") and len(w) > 1 and not re.match(r"^-\d", w):
                name, _, inline = w.lower().partition(":")
                if name in _PS_PATH_PARAMS or name in _PS_VALUE_PARAMS:
                    value = inline if inline else (words[i + 1] if i + 1 < len(words) else "")
                    i += 1 if inline else 2
                    if name in ("-itemtype", "-type"):
                        item_type = value.lower()
                    named.setdefault(name, []).append(value)
                    continue
                i += 1  # a switch: -Recurse, -Force, -Append
                continue
            positional.append(w)
            i += 1
        paths = [p for key in ("-path", "-literalpath", "-lp", "-pspath", "-filepath") for p in named.get(key, [])]

        def add(how, raw):
            for part in raw.split(","):
                target = _ps_resolve(part.strip(), cwd)
                if target:
                    writes.append((how, target))

        if cmd in _PS_CD:
            target = (paths or positional or [None])[0]
            cwd = _ps_resolve(target, cwd) if target else None
        elif cmd in _PS_REMOVE:
            for p in paths + positional:
                add("rm", p)
        elif cmd in _PS_COPY or cmd in _PS_MOVE:
            sources = paths or positional[:1]
            rest = positional if paths else positional[1:]
            for d in named.get("-destination", []) or rest[:1]:
                add("cp" if cmd in _PS_COPY else "mv", d)
            if cmd in _PS_MOVE:
                for p in sources:
                    add("mv-from", p)
        elif cmd in _PS_CONTENT:
            for p in paths or positional[:1]:
                add(cmd, p)
        elif cmd in _PS_NEW:
            how = "mkdir" if cmd in ("mkdir", "md") or item_type == "directory" else "new-item"
            for p in paths or positional[:1]:
                for n in named.get("-name", []) or [""]:
                    add(how, p.rstrip("/\\") + "/" + n if n else p)
        elif cmd in _PS_RENAME:
            for p in paths or positional[:1]:
                add("mv-from", p)
    return writes


def _absolute(path, cwd):
    if os.path.isabs(path) or re.match(r"^[A-Za-z]:", path) or path.startswith(("/", "\\")):
        return path
    return os.path.join(cwd or os.getcwd(), path)


def decide(tool_name, tool_input, cwd):
    """The reason to refuse the call, or None to let it run."""
    from guard import DATABASE_COMMANDS, database_calls, python_inline_calls, shell_writes

    if tool_name in WRITE_TOOLS:
        raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        if not raw:
            return None
        return agentcm_area(_absolute(raw, cwd))

    if tool_name in SHELL_TOOLS:
        command = str(tool_input.get("command") or "")
        if not command.strip():
            return None
        if tool_name == "PowerShell":
            # The guard's parser reads a POSIX shell, where a backslash escapes. PowerShell escapes with the backtick,
            # and a backslash there is a path separator, so it is read as one: `.construction\skills\x` stays a path.
            command = command.replace("\\", "/")
        if database_calls(command, DATABASE_COMMANDS | OTHER_DATABASE_CLIENTS):
            return DATABASE
        if python_inline_calls(command):
            return PY_INLINE
        writes = shell_writes(command, cwd or os.getcwd())
        if tool_name == "PowerShell":
            writes += powershell_writes(command, cwd or os.getcwd())
        for how, target in writes:
            reason = agentcm_area(target, how)
            if reason:
                return reason
        return None

    return None


def main():
    if os.environ.get(OFF) == "1":
        return
    try:
        event = json.load(sys.stdin)
        cwd = event.get("cwd") or ""
        if not (is_construction_project(os.environ.get("CLAUDE_PROJECT_DIR")) or is_construction_project(cwd)):
            return
        reason = decide(event.get("tool_name") or "", event.get("tool_input") or {}, cwd)
    except Exception:  # a broken hook lets the call through, and says why only in the debug log
        traceback.print_exc(file=sys.stderr)
        return
    if reason:
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                          "permissionDecisionReason": reason}}, sys.stdout)


if __name__ == "__main__":
    main()
    sys.exit(0)
