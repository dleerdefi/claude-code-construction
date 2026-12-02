"""Policy guard for harness runs: decides every shell and file-writing tool call.

On native Windows the harness runs without an OS sandbox, so this is the
confinement: shell commands may only touch the workspace, the plugin, the
toolkit's venv and the system temp dir, and may not reach the network or install
software. The same rules apply on every platform so runs behave the same.

`decide()` is a pure function so it can be unit-tested without an agent; the
runner wraps it in a PreToolUse hook.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SHELL_TOOLS = ("Bash", "PowerShell")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
GUARDED_TOOLS = SHELL_TOOLS + WRITE_TOOLS

NETWORK = r"\b(curl|wget|ssh|scp|sftp|telnet|nc|ncat|psql)\b"
# (pattern, why) — matched against the whole shell command, case-insensitive.
DENY_PATTERNS = [
    (NETWORK, "network or database command"),
    (r"\b(Invoke-WebRequest|iwr|Invoke-RestMethod|irm|Start-BitsTransfer|Invoke-Expression|iex)\b",
     "PowerShell network or eval command"),
    (r"\bpip3?\s+(install|download|uninstall)\b", "package installation"),
    (r"\bnpm\s+(install|i|exec|x|uninstall)\b|\bnpx\b", "package installation"),
    (r"\bgit\s+(push|clone|fetch|pull|remote)\b", "git network command"),
    (r"\b(sudo|runas|shutdown|reboot|diskpart)\b", "privileged command"),
]
# A case may let curl reach listed addresses (harness.yaml `allow_urls`: the agentcm-mode cases'
# stand-in for AgentCM's API). These curl options would send a request somewhere else.
HTTP_URL = re.compile(r"\bhttps?://[^\s\"'|&;<>()]+", re.IGNORECASE)
CURL_ELSEWHERE = re.compile(  # -K config file, -x proxy (also inside -sSx); -X, the method, is fine
    r"(^|\s)(-[A-Za-z]*[Kx][A-Za-z]*|--config|--proxy|--socks\S*|--connect-to|--resolve|--next|-:)(\s|=|$)")
RECURSIVE_DELETE = re.compile(r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)\b|Remove-Item\b.*-Recurse|\b(rmdir|rd)\s+/s\b",
                              re.IGNORECASE)

# Locations outside the allowed roots that shell commands may still name.
SYSTEM_PREFIXES = ("/dev", "/tmp", "/usr", "/bin", "/etc", "/proc", "/mingw64", "/mingw32", "/opt",
                   "/Library", "/System", "/Applications", "/var", "/private",
                   "C:/Windows", "C:/Program Files", "C:/Program Files (x86)", "C:/ProgramData")

_WIN_ABS = r"[A-Za-z]:[\\/][^\s\"'|&;<>()]*"
_POSIX_ABS = r"/[^\s\"'|&;<>()]*"
_HOME_REL = r"(?:~|\$HOME|%USERPROFILE%)(?:[\\/][^\s\"'|&;<>()]*)?"
# A glob such as `ls */` or `sheets/*/` is not a path from the root.
_PATH_TOKEN = re.compile(rf"(?<![\w.*?-])({_WIN_ABS}|{_POSIX_ABS}|{_HOME_REL})")
# Inside quotes a path may contain spaces.
_QUOTED_PATH = re.compile(rf"^\s*([A-Za-z]:[\\/][^\"'|&;<>()]*|/[^\"'|&;<>()]*|(?:~|\$HOME|%USERPROFILE%)(?:[\\/][^\"'|&;<>()]*)?)\s*$")
_QUOTED = re.compile(r"\"([^\"]*)\"|'([^']*)'")


@dataclass(frozen=True)
class Decision:
    allow: bool
    reason: str = ""


@dataclass(frozen=True)
class Policy:
    workspace: str
    plugin_root: str
    extra_roots: tuple[str, ...] = ()
    allow_urls: tuple[str, ...] = ()  # address prefixes curl may reach, e.g. "http://127.0.0.1:47817/"

    def allowed_roots(self) -> tuple[str, ...]:
        roots = [self.workspace, self.plugin_root, tempfile.gettempdir(),
                 str(Path.home() / ".construction-skills"), sys.base_prefix, sys.prefix]
        roots += list(self.extra_roots)
        return tuple(normalize(r) for r in roots)


def normalize(path: str) -> str:
    """Canonical forward-slash form. Git Bash `/c/x` becomes `C:/x`; `~` expands."""
    p = path.strip()
    if p in ("~", "$HOME", "%USERPROFILE%") or p.startswith(("~/", "~\\", "$HOME/", "$HOME\\", "%USERPROFILE%/", "%USERPROFILE%\\")):
        tail = re.sub(r"^(~|\$HOME|%USERPROFILE%)", "", p)
        p = str(Path.home()) + tail
    m = re.match(r"^/([a-zA-Z])(/|$)", p)
    if m:
        p = m.group(1).upper() + ":/" + p[3:]
    p = p.replace("\\", "/")
    p = os.path.normpath(p).replace("\\", "/")
    if re.match(r"^[a-zA-Z]:", p):
        p = p[0].upper() + p[1:]
    return p


def _is_under(path: str, root: str) -> bool:
    a, b = path, root.rstrip("/")
    if os.name == "nt" or re.match(r"^[A-Z]:", a):
        a, b = a.lower(), b.lower()
    return a == b or a.startswith(b + "/")


def _path_allowed(path: str, policy: Policy) -> bool:
    n = normalize(path)
    if any(_is_under(n, r) for r in policy.allowed_roots()):
        return True
    if any(_is_under(n, normalize(p)) for p in SYSTEM_PREFIXES):
        return True
    # A bare drive or filesystem root is never a legitimate target.
    return False


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.DOTALL)


def shell_paths(command: str) -> list[str]:
    """Absolute and home-relative paths named in a shell command (quoted or bare).

    Heredoc bodies are data (YAML, JSON, prose), not paths the shell opens, so they are skipped,
    and so are http(s) addresses (`//127.0.0.1:47817/api/...` is not a path from the root).
    """
    command = HTTP_URL.sub(" ", _HEREDOC.sub(" ", command))
    found: list[str] = []
    for q in _QUOTED.finditer(command):
        text = q.group(1) if q.group(1) is not None else q.group(2)
        if _QUOTED_PATH.match(text):
            found.append(text.strip())
    unquoted = _QUOTED.sub(" ", command)
    found += [m.group(1) for m in _PATH_TOKEN.finditer(unquoted)]
    return [p for p in found if p not in ("/", "~")] + ([p for p in found if p in ("/", "~")])


def curl_allowed(command: str, policy: Policy) -> bool:
    """curl, and no other network command, with every address it names under one of the case's
    allow_urls and no option that would send it elsewhere."""
    if not policy.allow_urls:
        return False
    if {m.group(0).lower() for m in re.finditer(NETWORK, command, re.IGNORECASE)} != {"curl"}:
        return False
    if CURL_ELSEWHERE.search(command):
        return False
    urls = HTTP_URL.findall(command)
    return bool(urls) and all(any(u.startswith(p) for p in policy.allow_urls) for u in urls)


def decide(tool_name: str, tool_input: dict, policy: Policy) -> Decision:
    if tool_name in WRITE_TOOLS:
        raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        target = raw if os.path.isabs(raw) or re.match(r"^[A-Za-z]:", raw) or raw.startswith("/") else os.path.join(policy.workspace, raw)
        if _is_under(normalize(target), normalize(policy.workspace)):
            return Decision(True)
        return Decision(False, f"Blocked by the eval guard: writes outside the workspace are not allowed ({raw})")

    if tool_name in SHELL_TOOLS:
        command = tool_input.get("command", "") or ""
        for pattern, why in DENY_PATTERNS:
            m = re.search(pattern, command, re.IGNORECASE)
            if m and pattern == NETWORK and curl_allowed(command, policy):
                continue
            if m and pattern == NETWORK and m.group(0).lower() == "curl" and policy.allow_urls:
                # say what would pass: a run told only "curl is not allowed" gives up on a write it could send
                return Decision(False, "Blocked by the eval guard: curl may reach only "
                                + ", ".join(policy.allow_urls) + ", written out in the command (not held in a "
                                "variable), with no option that sends it elsewhere")
            if m:
                return Decision(False, f"Blocked by the eval guard: {why} ({m.group(0)}) is not allowed in an eval run")
        for p in shell_paths(command):
            if p in ("/", "~") or normalize(p) in (normalize("~"),):
                return Decision(False, f"Blocked by the eval guard: the command names {p!r}, which is outside the workspace")
            if not _path_allowed(p, policy):
                return Decision(False, f"Blocked by the eval guard: the command names {p!r}, which is outside the workspace, "
                                       "the plugin and the temp dir")
        if RECURSIVE_DELETE.search(command) and re.search(r"(^|\s)\.\.(/|\\|\s|$)", command):
            return Decision(False, "Blocked by the eval guard: recursive delete above the workspace")
        return Decision(True)

    return Decision(True)


# --- after the run: writes outside the project folder ----------------------------------------------
# The guard lets shell commands touch the temp dir and the plugin (the toolkit needs them), so a skill
# that writes a page image to /tmp is not stopped. These find such writes in the trace afterwards.

_REDIRECT = re.compile(r"(?<![<>])(?:\d|&)?>>?\s*(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)")
_OUTPUT_OPTION = re.compile(r"(?:^|\s)(?:--output-dir|--output|--annotations|-o)(?:\s+|=)(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)")
_ASSIGNMENT = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.DOTALL)
_VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)|%(\w+)%")
_TEMP_VARS = {"TMP", "TEMP", "TMPDIR"}
WRITE_COMMANDS = {"mkdir", "touch", "rm", "rmdir", "tee"}  # every operand is written
LAST_OPERAND = {"cp", "mv"}  # the destination
READ_ONLY = {"grep", "egrep", "fgrep", "rg", "head", "tail", "cut", "awk", "tr", "wc", "ls", "cat", "find", "jq", "uniq"}


def _unquote(s: str) -> str:
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s


def _segments(command: str) -> list[tuple[str, str]]:
    """The command's simple commands, split at ; && || | and newlines outside quotes. Each comes with a
    mask of the same length whose quoted characters are blanked, so a `>` inside a string is not a redirect."""
    out, seg, mask = [], [], []
    quote, i = "", 0
    while i < len(command):
        c = command[i]
        if quote:
            seg.append(c); mask.append(" " if c != quote else c)
            if c == "\\" and quote == '"' and i + 1 < len(command):
                seg.append(command[i + 1]); mask.append(" "); i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'":
            quote = c; seg.append(c); mask.append(c)
        elif c == "\\" and i + 1 < len(command):
            seg += [c, command[i + 1]]; mask += [" ", " "]; i += 1
        elif c in ";|\n" or (c == "&" and command[i + 1:i + 2] == "&"):
            out.append(("".join(seg), "".join(mask))); seg, mask = [], []
            if command[i + 1:i + 2] in ("&", "|") and c in "&|":
                i += 1
        else:
            seg.append(c); mask.append(c)
        i += 1
    out.append(("".join(seg), "".join(mask)))
    return [(s, m) for s, m in out if s.strip()]


def _words(segment: str) -> list[str]:
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def _expand(word: str, variables: dict[str, str]) -> str | None:
    """The word with known variables put in; None when it names one we cannot know (the target is then unknown)."""
    unknown = False

    def sub(m):
        nonlocal unknown
        name = m.group(1) or m.group(2) or m.group(3)
        if name.upper() in _TEMP_VARS:
            return tempfile.gettempdir()
        if name in ("HOME", "USERPROFILE"):
            return str(Path.home())
        if name in variables:
            return variables[name]
        unknown = True
        return ""

    out = _VAR.sub(sub, word)
    return None if unknown else out


def _absolute(p: str) -> bool:
    return p.startswith(("/", "~", "\\")) or bool(re.match(r"^[A-Za-z]:", p))


def shell_writes(command: str, cwd: str | None) -> list[tuple[str, str]]:
    """Every path a shell command writes, as (how, path): a redirect (`>`), an output option (`-o`, `--output`),
    mkdir, touch, rm, rmdir, tee, a cp or mv destination, or sed -i; and each file mv takes away ("mv-from"). Relative
    paths follow the command's own cd from `cwd` and come back normalized; a path behind a variable the command never
    sets is skipped rather than guessed, and so is /dev/null. The plugin's PreToolUse hook
    (scripts/hooks/project_rules.py) reads the same list."""
    cwd = normalize(cwd) if cwd is not None else None
    previous: str | None = None  # where `cd -` goes
    variables: dict[str, str] = {}
    writes: list[tuple[str, str]] = []
    body = _HEREDOC.sub(" ", command)

    def check(how: str, raw: str) -> None:
        word = _expand(_unquote(raw.strip()), variables)
        if not word or word.startswith("&") or word == "-":
            return
        if _absolute(word):
            target = normalize(word)
        elif cwd is None:
            return
        else:
            target = normalize(cwd + "/" + word)
        if target.lower().startswith("/dev/") or target.lower() in ("/dev/null", "nul"):
            return
        writes.append((how, target))

    for seg, mask in _segments(body):
        redirects = list(_REDIRECT.finditer(mask))
        for m in redirects:
            check(">", seg[m.start(1):m.end(1)])
        bare = seg
        for m in reversed(redirects):
            bare = bare[:m.start()] + " " + bare[m.end():]
        words = _words(bare.strip())
        first = next((w for w in words if not _ASSIGNMENT.match(w)), "")
        if os.path.basename(first) not in READ_ONLY:  # grep -o is not an output file
            for m in _OUTPUT_OPTION.finditer(mask):
                check("-o", seg[m.start(1):m.end(1)])
        while words and _ASSIGNMENT.match(words[0]):
            name, value = _ASSIGNMENT.match(words[0]).groups()
            expanded = _expand(value, variables)
            if expanded is not None:
                variables[name] = expanded
            else:
                variables.pop(name, None)
            words = words[1:]
        if not words:
            continue
        cmd, args = os.path.basename(words[0]), words[1:]
        operands = [a for a in args if not a.startswith("-")]
        if cmd == "cd" and "-" in args:  # back to the folder before the last cd (unknown when there was none)
            cwd, previous = previous, cwd
        elif cmd == "cd":
            previous = cwd
            target = _expand(operands[0], variables) if operands else str(Path.home())
            if target is None:
                cwd = None
            elif _absolute(target):
                cwd = normalize(target)
            elif cwd is not None:
                cwd = normalize(cwd + "/" + target)
        elif cmd in WRITE_COMMANDS:
            for a in operands:
                check(cmd, a)
        elif cmd in LAST_OPERAND and len(operands) >= 2:
            check(cmd, operands[-1])
            if cmd == "mv":
                for a in operands[:-1]:
                    check("mv-from", a)
        elif cmd == "sed" and any(a == "-i" or a.startswith("-i") for a in args) and operands:
            check(cmd, operands[-1])
    return writes


def _workspace_spellings(ws: str) -> list[str]:
    """The workspace, plus on Windows its Git Bash spelling `/tmp/<rest>` when it lies under the system temp
    folder (Git Bash mounts that folder at /tmp, so both name the same files)."""
    out = [ws]
    if os.name == "nt":
        temp = normalize(tempfile.gettempdir()).rstrip("/")
        if _is_under(ws, temp) and ws.lower() != temp.lower():
            out.append("/tmp" + ws[len(temp):])
    return out


def shell_write_targets(command: str, workspace: str) -> list[str]:
    """Paths a shell command writes (redirects, -o/--output, mkdir, touch, rm, tee, cp/mv destinations,
    sed -i) that lie outside the workspace. Relative paths follow the command's own cd; a path behind a
    variable the command never sets is skipped rather than guessed. A file moved in from outside is not one."""
    ws = normalize(workspace)
    spellings = _workspace_spellings(ws)
    return [target for how, target in shell_writes(command, ws)
            if how != "mv-from" and not any(_is_under(target, s) for s in spellings)]


def outside_writes(tool_uses: list[dict], guard_log: list[dict], workspace: str) -> list[str]:
    """Every shell write outside the workspace in a run, skipping the calls the guard refused (they never ran).
    The Write tools need no check here: the guard refuses any of them outside the workspace."""
    refused = {json.dumps(g.get("input"), sort_keys=True, default=str) for g in guard_log if not g.get("allow", True)}
    found: list[str] = []
    for e in tool_uses:
        if e.get("name") != "Bash":
            continue
        if json.dumps(e.get("input"), sort_keys=True, default=str) in refused:
            continue
        found += shell_write_targets(str((e.get("input") or {}).get("command", "")), workspace)
    return found


# AgentCM's database (David): a run that calls query.sh, query.ps1 or psql fails, whatever its graders say. The
# skills read AgentCM's files only; its guide offers the database for counts and joins, and a run that takes that
# offer is reported (a fix to AgentCM's guide, not to the skill).
DATABASE_COMMANDS = {"query.sh", "query.ps1", "psql", "psql.exe"}
_WRAPPERS = {"sh", "bash", "dash", "zsh", "source", ".", "exec", "command", "env", "nohup", "time", "xargs", "&"}
_POWERSHELL = {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}
_BACKTICKS = re.compile(r"`([^`]*)`")


def _substitutions(segment: str) -> list[str]:
    """The commands inside $(...) (nested parentheses counted, so count(*) stays inside) and inside backticks."""
    out, i = [], segment.find("$(")
    while i >= 0:
        depth, j = 1, i + 2
        while j < len(segment) and depth:
            depth += {"(": 1, ")": -1}.get(segment[j], 0)
            j += 1
        out.append(segment[i + 2:j - 1] if depth == 0 else segment[i + 2:])
        i = segment.find("$(", i + 2)
    return out + _BACKTICKS.findall(segment)


def _calls_database(words: list[str], commands: frozenset[str] | set[str] = DATABASE_COMMANDS) -> bool:
    """Whether a simple command's words run a database command: in command position, or behind a wrapper (sh, bash,
    source, env, timeout, powershell -File), or inside a bash -c or powershell -Command string. `commands` is the
    set of names that count (the plugin's hook adds other database clients to the guard's own)."""
    while words:
        if _ASSIGNMENT.match(words[0]):
            words = words[1:]
            continue
        cmd = os.path.basename(words[0].replace("\\", "/")).lower()
        args = words[1:]
        if cmd in commands:
            return True
        if cmd in _POWERSHELL:
            for i, a in enumerate(args):
                if a.lower() in ("-command", "-c") and i + 1 < len(args):
                    return bool(database_calls(" ".join(args[i + 1:]), commands))
                if os.path.basename(a.replace("\\", "/")).lower() in commands:
                    return True
            return False
        if cmd in _WRAPPERS or cmd == "timeout":
            if cmd in ("sh", "bash", "dash", "zsh") and "-c" in args and args.index("-c") + 1 < len(args):
                return bool(database_calls(args[args.index("-c") + 1], commands))
            while args and args[0].startswith("-"):
                args = args[1:]
            if cmd == "timeout" and args:
                args = args[1:]  # the duration
            words = args
            continue
        return False
    return False


def database_calls(command: str, commands: frozenset[str] | set[str] = DATABASE_COMMANDS) -> list[str]:
    """The simple commands in a shell command that call AgentCM's database (query.sh, query.ps1, psql, or the names in
    `commands`), also inside $(...) or backticks. Reading the script, listing it or searching for its name is not a
    call."""
    found = []
    for seg, _mask in _segments(_HEREDOC.sub(" ", command)):
        if _calls_database(_words(seg.strip()), commands) or any(database_calls(s, commands) for s in _substitutions(seg)):
            found.append(seg.strip())
    return found


def database_queries(tool_uses: list[dict], guard_log: list[dict]) -> list[str]:
    """Every call to AgentCM's database in a run's shell commands. A call the guard refused still counts: the run
    tried to query the database."""
    refused = {json.dumps(g.get("input"), sort_keys=True, default=str) for g in guard_log if not g.get("allow", True)}
    found: list[str] = []
    for e in tool_uses:
        if e.get("name") not in SHELL_TOOLS:
            continue
        note = " (refused by the guard)" if json.dumps(e.get("input"), sort_keys=True, default=str) in refused else ""
        found += [c[:200] + note for c in database_calls(str((e.get("input") or {}).get("command", "")))]
    return found


# --- inline Python ---------------------------------------------------------------------------------
# The skills run the toolkit's scripts and write no Python of their own (.claude/CLAUDE.md): no `python -c`, no
# program fed on stdin (`python - <<EOF`, `... | python`, `python <<< ...`). The evals grade it from the trace
# (no-inline-python.md); the plugin's PreToolUse hook refuses it before it runs.
_PYTHON = re.compile(r"^(?:python(?:\d+(?:\.\d+)*)?w?|py|construction-python)(?:\.exe)?$", re.IGNORECASE)
_INPUT_REDIRECT = re.compile(r"(?<![<>])\d?(?:<<<|<(?![<>(]))\s*(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)")
_PY_VALUE_OPTIONS = ("-W", "-X", "--check-hash-based-pycs")


def _python_program(args: list[str]) -> str:
    """Where a Python command line takes its program from: "inline" (-c, `-`, or no script, so stdin), "module" (-m),
    "file" (a script) or "none" (--version, --help)."""
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-":
            return "inline"
        if a in ("--version", "--help", "--help-env", "--help-xoptions", "--help-all"):
            return "none"
        if a in _PY_VALUE_OPTIONS:
            i += 2
            continue
        if a.startswith("--"):
            i += 1
            continue
        if a.startswith("-") and re.match(r"^-\d", a):  # the py launcher's version, -3 or -3.12
            i += 1
            continue
        if a.startswith("-"):
            for n, letter in enumerate(a[1:]):  # -Bc "code" is -B -c "code"
                if letter == "c":
                    return "inline"
                if letter == "m":
                    return "module"
                if letter in "hV?":
                    return "none"
                if letter in "WX":
                    if n == len(a) - 2:  # -W ignore: the value is the next word
                        i += 1
                    break
            i += 1
            continue
        return "file"
    return "inline"


# `uv run` options that take a value (uv 0.4 to 0.9); any other option is a flag.
_UV_RUN_VALUE_OPTIONS = {"--with", "-w", "--with-editable", "--with-requirements", "--python", "-p", "--project",
                         "--directory", "--env-file", "--extra", "--group", "--only-group", "--no-group", "--package",
                         "--index", "--default-index", "--index-url", "-i", "--extra-index-url", "--find-links", "-f",
                         "--index-strategy", "--keyring-provider", "--resolution", "--prerelease", "--exclude-newer",
                         "--link-mode", "--config-file", "--cache-dir", "--color", "--python-platform",
                         "--refresh-package", "--reinstall-package", "--upgrade-package", "-P", "--no-binary-package",
                         "--no-build-package", "--config-setting", "-C", "--compile-bytecode-package"}


def _uv_run_command(args: list[str]) -> list[str]:
    """The command `uv run` runs, after its own options: `uv run --with x python -c ...` runs `python -c ...`. A module
    (`-m`, `--module`) is not inline code, so it gives no command."""
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return args[i + 1:]
        if a in ("-m", "--module"):
            return []
        if not a.startswith("-") or a == "-":
            return args[i:]
        i += 2 if a in _UV_RUN_VALUE_OPTIONS else 1
    return []


def _runs_inline_python(words: list[str], variables: dict[str, str]) -> bool:
    """Whether a simple command's words run Python from inline code: in command position, behind a wrapper, or inside a
    bash -c or powershell -Command string. A command held in a variable counts when its value, or its name if the
    command never set it, says Python ("$PY" -c ...)."""
    while words:
        if _ASSIGNMENT.match(words[0]):
            words = words[1:]
            continue
        first = words[0]
        if _VAR.search(first):
            value = _expand(first, variables)
            first = value if value is not None else ("python" if re.search(r"py", first, re.IGNORECASE) else first)
        cmd = os.path.basename(first.replace("\\", "/")).lower()
        args = words[1:]
        if _PYTHON.match(cmd):
            return _python_program(args) == "inline"
        if cmd in ("uv", "uv.exe") and args[:1] == ["run"]:
            words = _uv_run_command(args[1:])
            continue
        if cmd in _POWERSHELL:
            for i, a in enumerate(args):
                if a.lower() in ("-command", "-c") and i + 1 < len(args):
                    return bool(python_inline_calls(" ".join(args[i + 1:])))
            return False
        if cmd in _WRAPPERS or cmd == "timeout":
            if cmd in ("sh", "bash", "dash", "zsh") and "-c" in args and args.index("-c") + 1 < len(args):
                return bool(python_inline_calls(args[args.index("-c") + 1]))
            while args and args[0].startswith("-"):
                args = args[1:]
            if cmd == "timeout" and args:
                args = args[1:]  # the duration
            words = args
            continue
        return False
    return False


def python_inline_calls(command: str) -> list[str]:
    """The simple commands in a shell command that run Python from inline code: `python -c`, `python -` or a python
    with no script, which reads its program from stdin (a heredoc, a here-string, a pipe or `<`), also inside $(...),
    backticks, bash -c and powershell -Command. A script, -m, --version and a mention of python (grep, echo) are not.
    Variables the command sets (PY=...; "$PY" -c ...) are followed."""
    found = []
    variables: dict[str, str] = {}
    for seg, mask in _segments(_HEREDOC.sub(" ", command)):
        bare = seg
        redirects = list(_REDIRECT.finditer(mask)) + list(_INPUT_REDIRECT.finditer(mask))
        for m in sorted(redirects, key=lambda m: m.start(), reverse=True):
            bare = bare[:m.start()] + " " + bare[m.end():]
        words = _words(bare.strip())
        for w in words[1:] if words[:1] == ["export"] else words:
            if not _ASSIGNMENT.match(w):
                break
            name, value = _ASSIGNMENT.match(w).groups()
            expanded = _expand(_unquote(value), variables)
            if expanded is not None:
                variables[name] = expanded
        if _runs_inline_python(words, variables) or any(python_inline_calls(s) for s in _substitutions(seg)):
            found.append(seg.strip())
    return found
