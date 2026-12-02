#!/usr/bin/env python3
"""PreToolUse hook: holds the skills' hard rules while Claude works in a construction project.

The rules are in the skills and in .claude/CLAUDE.md; the evals grade them from the trace afterwards. Prose is
advice, so this hook refuses a breaking call before it runs and says what to do instead:

- Read on a .pdf, unless `pages` names one page: construction-guide's reading order goes AgentCM's files and crop.sh,
  the text layer (pdf_text.py), a rasterized image, and only then the PDF itself, one page at a time, when the toolkit
  can't rasterize it. The hook can't tell whether rasterizing failed, so it allows any one-page read; the guide and the
  evals hold the order.
- A Python file written (Write, Edit, MultiEdit, NotebookEdit, or from the shell), or Python run from inline code
  (python -c, a program fed on stdin): the toolkit's scripts are the only code a skill runs.
- A write, move or delete under .construction/ outside .construction/skills/, with any tool: that is AgentCM's
  data. Creating the .construction folder itself is allowed. .construction/skills/corrections.tsv is written only by
  corrections_append.py.
- A call to AgentCM's database: never run `query.sh` or `query.ps1`, nor its database client.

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
import sys
import traceback
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / "evals" / "harness"))

READ_TOOLS = ("Read",)
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SHELL_TOOLS = ("Bash", "PowerShell")
SETUP_SECTION = "## Construction Project Context"
OFF = "CONSTRUCTION_SKILLS_NO_RULES_HOOK"

LEAD = "Blocked by the construction plugin's project rules: "
PDF = (LEAD + "a construction PDF is never read whole. Read it in construction-guide's order: with AgentCM, its files "
       "and crop.sh; then the page's text with pdf_text.py; then rasterize_page.py and read the PNG. Only if "
       "rasterize_page.py fails on the page, read that one page here with pages (\"pages\": \"3\") and say so in "
       "your answer.")
ONE_PAGE = re.compile(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$")
PY_FILE = (LEAD + "a skill writes no Python file. Run the toolkit's scripts through construction-python and write "
           "JSON or YAML with the Write tool. If the toolkit can't do what the task needs, say so instead.")
PY_INLINE = (LEAD + "no inline Python (python -c, or a program fed on stdin or through a heredoc). Run the toolkit's "
             "scripts through construction-python. If the toolkit can't do what the task needs, say so instead.")
AGENTCM_DATA = (LEAD + "everything in .construction/ outside .construction/skills/ is AgentCM's: read it, never write, "
                "move or delete it. Working files go under .construction/skills/<skill>/, crops come only from "
                "crop.sh, and a correction of AgentCM's data goes through corrections_append.py.")
CORRECTIONS = LEAD + ".construction/skills/corrections.tsv is written only by corrections_append.py."
DATABASE = (LEAD + "never run `query.sh` or `query.ps1`, nor any other query of AgentCM's database, whatever "
            ".construction/CLAUDE.md offers. Read its files instead: INDEX.md, sheets/, schedules/, tags.tsv, "
            "xrefs.tsv, specs/.")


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
    """Which rule a write to this path breaks: AGENTCM_DATA (under .construction/ outside skills/, or the folder itself
    unless it is being created), CORRECTIONS (the corrections file), or None."""
    parts = _parts(path)
    if ".construction" not in parts:
        return None
    rest = parts[len(parts) - parts[::-1].index(".construction"):]  # after the last .construction
    if not rest:
        return None if how == "mkdir" else AGENTCM_DATA
    if rest[0] != "skills":
        return AGENTCM_DATA
    if rest[1:] == ["corrections.tsv"]:
        return CORRECTIONS
    return None


def one_page(pages):
    """True when the Read tool's pages names a single page: "3", or "3-3"."""
    match = ONE_PAGE.match(str(pages or ""))
    return bool(match) and (match.group(2) is None or match.group(1) == match.group(2))


def is_python_file(path):
    return path.lower().endswith((".py", ".pyw"))


def _absolute(path, cwd):
    if os.path.isabs(path) or re.match(r"^[A-Za-z]:", path) or path.startswith(("/", "\\")):
        return path
    return os.path.join(cwd or os.getcwd(), path)


def decide(tool_name, tool_input, cwd):
    """The reason to refuse the call, or None to let it run."""
    from guard import database_calls, python_inline_calls, shell_writes

    if tool_name in READ_TOOLS:
        if str(tool_input.get("file_path") or "").lower().endswith(".pdf") and not one_page(tool_input.get("pages")):
            return PDF
        return None

    if tool_name in WRITE_TOOLS:
        raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        if not raw:
            return None
        if is_python_file(raw):
            return PY_FILE
        return agentcm_area(_absolute(raw, cwd))

    if tool_name in SHELL_TOOLS:
        command = str(tool_input.get("command") or "")
        if not command.strip():
            return None
        if database_calls(command):
            return DATABASE
        if python_inline_calls(command):
            return PY_INLINE
        for how, target in shell_writes(command, cwd or os.getcwd()):
            if is_python_file(target) and how not in ("rm", "rmdir"):
                return PY_FILE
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
