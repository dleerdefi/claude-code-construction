"""scripts/hooks/project_rules.py: the PreToolUse hook refuses what the owner's rules forbid, in a construction project only.

It blocks exactly three things: inline Python, a write under .construction/ outside .construction/skills/, and a
database client. Every other call is allowed, and the tests below pin both sides.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "hooks" / "project_rules.py"
sys.path.insert(0, str(SCRIPT.parent))
import project_rules as rules  # noqa: E402

PLUGIN = "/home/pe/.claude/plugins/cache/construction-skills/construction/0.6.1"
PY = f'"{PLUGIN}/bin/construction-python"'
PROJECT = "/home/pe/Projects/Middle School"
WIN_PROJECT = "C:\\Jobs\\Middle School"


def bash(command, cwd=PROJECT):
    return rules.decide("Bash", {"command": command}, cwd)


def pwsh(command, cwd=WIN_PROJECT):
    return rules.decide("PowerShell", {"command": command}, cwd)


class OnlyThreeRules(unittest.TestCase):
    """What the hook does not block: anything outside the three rules, the eval guard's own deny classes included."""

    def test_reads_are_never_decided(self):
        for path in ("01 - Drawings/A-101.PDF", ".construction/INDEX.md", "notes.pdf.txt"):
            with self.subTest(path=path):
                self.assertIsNone(rules.decide("Read", {"file_path": f"{PROJECT}/{path}"}, PROJECT))

    def test_python_files_may_be_written(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            with self.subTest(tool=tool):
                self.assertIsNone(rules.decide(tool, {"file_path": f"{PROJECT}/helper.py"}, PROJECT))
        for cmd in ("cat > helper.py <<'EOF'\nprint(1)\nEOF", "cp a.txt b.py", "mv a.txt b.py"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_corrections_file_is_working_data(self):
        self.assertIsNone(rules.decide("Edit", {"file_path": f"{PROJECT}/.construction/skills/corrections.tsv"}, PROJECT))
        self.assertIsNone(bash('printf "x\\n" >> .construction/skills/corrections.tsv'))

    def test_the_eval_guards_deny_classes_are_allowed(self):
        for cmd in ("curl -sS https://example.com/x", "pip install pandas", "git push origin main",
                    "rm -rf build/old", "rm -rf ../elsewhere", "cp a.txt /somewhere/else/a.txt",
                    "ls /etc", "npx something"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_scripts_and_modules_run(self):
        for cmd in ("python scripts/x.py -c cfg", "python3 -m json.tool a.json", "py -3 scripts/x.py",
                    f'{PY} "{PLUGIN}/scripts/pdf/pdf_text.py" "01 - Drawings/A-101.pdf"',
                    "uv run scripts/x.py -c cfg", "uv run python scripts/x.py", "uv run -m json.tool a.json",
                    "uv run --with pandas python -m pytest"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_reading_and_copying_out_of_construction(self):
        for cmd in ('grep -n "DOOR" .construction/sheets/A-601.txt', "cat .construction/INDEX.md",
                    "cp .construction/schedules/A-601-1.tsv out.tsv",
                    "cp -R .construction/spec_text/. .construction/skills/spec_text/",
                    "sh .construction/crop.sh A-101 0.41 0.22 0.08 0.03"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_working_data_under_skills_in_every_form(self):
        for path in (".construction/skills/a.json", ".construction\\skills\\a.json",
                     f"{PROJECT}/.construction/skills/a.json"):
            with self.subTest(path=path):
                self.assertIsNone(rules.decide("Write", {"file_path": path}, PROJECT))
        self.assertIsNone(rules.decide("Write", {"file_path": f"{WIN_PROJECT}\\.construction\\skills\\a.json"},
                                       WIN_PROJECT))
        for cmd in ('mkdir -p ".construction/skills/x/pages"', f'mkdir -p "{PROJECT}/.construction/skills/x"',
                    "echo 1 > .construction/skills/x/a.txt", "mkdir -p .construction"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))


class FileTools(unittest.TestCase):
    def test_agentcm_data_is_refused(self):
        for path in (".construction/INDEX.md", ".construction/sheets/A-101.txt", ".construction/crops/A-101_0.1_0.1_0.2_0.2.png",
                     ".construction/project.yaml"):
            with self.subTest(path=path):
                self.assertEqual(rules.decide("Write", {"file_path": f"{PROJECT}/{path}"}, PROJECT), rules.AGENTCM_DATA)

    def test_working_data_and_deliverables_are_written(self):
        for path in (".construction/skills/bid-tabulator/state.json", ".construction/skills/rfi-drafter/outbox/x.json",
                     "Submittals/Submittal Log.xlsx", "CLAUDE.md"):
            with self.subTest(path=path):
                self.assertIsNone(rules.decide("Write", {"file_path": f"{PROJECT}/{path}"}, PROJECT))

    def test_windows_paths(self):
        self.assertEqual(rules.decide("Write", {"file_path": "C:\\Jobs\\MS\\.construction\\tags.tsv"}, "C:\\Jobs\\MS"),
                         rules.AGENTCM_DATA)
        self.assertIsNone(rules.decide("Write", {"file_path": "C:\\Jobs\\MS\\.construction\\skills\\a.json"}, "C:\\Jobs\\MS"))

    def test_notebook_path(self):
        self.assertEqual(rules.decide("NotebookEdit", {"notebook_path": f"{PROJECT}/.construction/x.ipynb"}, PROJECT),
                         rules.AGENTCM_DATA)


class ShellCommands(unittest.TestCase):
    def test_toolkit_scripts_run(self):
        allowed = [
            f'{PY} "{PLUGIN}/scripts/pdf/rasterize_page.py" "01 - Drawings/A-101.pdf" 1 '
            '--output ".construction/skills/code-researcher/pages/A-101_p1.png"',
            f'cd "01 - Drawings" && CONSTRUCTION_SKILLS_NO_BOOTSTRAP=1 {PY} "{PLUGIN}/scripts/pdf/pdf_text.py" set.pdf',
            "sh .construction/crop.sh A-101 0.41 0.22 0.08 0.03",
            'grep -n "DOOR" .construction/sheets/A-601.txt',
            'mkdir -p ".construction/skills/schedule-extractor/outbox"',
            'mkdir -p .construction',
            'curl -sS --fail-with-body -X POST "http://127.0.0.1:47817/projects/p1/tag-detections/ingest" '
            '-H "Content-Type: application/json" -d @".construction/skills/tag-audit-and-takeoff/outbox/a.json" '
            '&& mkdir -p ".construction/skills/tag-audit-and-takeoff/sent" '
            '&& mv ".construction/skills/tag-audit-and-takeoff/outbox/a.json" ".construction/skills/tag-audit-and-takeoff/sent/"',
            "ls .construction/skills/*.py",
            "grep -rn query.sh .construction/CLAUDE.md",
            "python3 --version",
            "rm .construction/skills/bid-tabulator/helper.py",
            f'{PY} "{PLUGIN}/scripts/corrections_append.py" --sheet A-101 --kind room --once',
        ]
        for cmd in allowed:
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_inline_python_is_refused(self):
        for cmd in ('python3 -c "import fitz"', f"{PY} - <<'EOF'\nprint(1)\nEOF", "cat a.json | python3",
                    f"{PY} -c 'import sys; print(sys.executable)'"):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.PY_INLINE)

    def test_inline_python_through_uv_run(self):
        for cmd in ('uv run python -c "print(1)"', "uv run python3 - <<'EOF'\nprint(1)\nEOF",
                    'uv run --with pdfplumber python -c "import pdfplumber"', 'uv run -- python -c "1"',
                    "echo 'print(1)' | uv run python", 'uv run --python 3.12 python -c "1"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.PY_INLINE)

    def test_agentcm_data_is_refused(self):
        for cmd in ("echo x >> .construction/tags.tsv", 'sed -i "s/A/B/" .construction/xrefs.tsv',
                    "rm -rf .construction", "rm -rf .construction/sheets", "mv .construction/INDEX.md old.md",
                    "cd .construction && touch INDEX.md", "cp crop.png .construction/crops/", "cp a.txt .construction/",
                    f'cd "{PROJECT}/01 - Drawings" && cp a.png ../.construction/index/'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.AGENTCM_DATA)

    def test_database_is_refused(self):
        for cmd in ('sh .construction/query.sh "select count(*) from tags"', "psql -c 'select 1'",
                    'powershell -File .construction/query.ps1 "select 1"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.DATABASE)

    def test_every_database_client_is_refused(self):
        for cmd in ("pg_dump -d agentcm > dump.sql", "pg_restore -d agentcm dump.sql", 'mysql -e "select 1"',
                    'sqlite3 data.db "select 1"', 'mongosh --eval "db.x.find()"', "mongo agentcm",
                    'C:/PostgreSQL/16/bin/pg_dump.exe -d agentcm', 'bash -c "sqlite3 x.db .tables"',
                    'echo $(mysql -N -e "select 1")'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.DATABASE)

    def test_a_mention_of_a_database_client_is_not_a_call(self):
        for cmd in ("grep -rn sqlite3 notes.txt", 'echo "never run mysql"', "ls pg_dump"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_powershell_tool_too(self):
        self.assertEqual(rules.decide("PowerShell", {"command": 'python -c "1"'}, PROJECT), rules.PY_INLINE)

    def test_other_tools_are_not_decided(self):
        self.assertIsNone(rules.decide("Glob", {"pattern": "**/*.pdf"}, PROJECT))
        self.assertIsNone(rules.decide("Grep", {"pattern": "x", "path": f"{PROJECT}/.construction"}, PROJECT))


class PowerShellWrites(unittest.TestCase):
    """The PowerShell tool's write cmdlets and their aliases, with backslash paths kept as PowerShell reads them."""

    def test_write_cmdlets_under_agentcm_data_are_refused(self):
        for cmd in ("Remove-Item .construction\\tags.tsv", "Remove-Item -Recurse -Force .construction\\sheets",
                    "Remove-Item -Path '.construction\\INDEX.md'", "del .construction\\xrefs.tsv",
                    "Copy-Item crop.png .construction\\crops\\", "Copy-Item -Path a.txt -Destination .construction\\a.txt",
                    "Move-Item .construction\\INDEX.md old.md", "Move-Item -Path a.txt -Destination '.construction\\b.txt'",
                    "Set-Content .construction\\tags.tsv 'x'", "Set-Content -Path .construction\\tags.tsv -Value x",
                    "Add-Content .construction\\pending.tsv 'x'",
                    "'x' | Out-File .construction\\tags.tsv", "'x' | Out-File -FilePath .construction\\tags.tsv -Append",
                    "New-Item -ItemType File .construction\\new.txt", "New-Item -Path .construction -Name x.txt",
                    "Rename-Item .construction\\INDEX.md old.md", "rm .construction\\tags.tsv",
                    f"Remove-Item '{WIN_PROJECT}\\.construction\\tags.tsv'",
                    "Set-Location .construction; Remove-Item tags.tsv"):
            with self.subTest(cmd=cmd):
                self.assertEqual(pwsh(cmd), rules.AGENTCM_DATA)

    def test_write_cmdlets_elsewhere_are_allowed(self):
        for cmd in ("New-Item -ItemType Directory -Force .construction\\skills\\x\\pages",
                    "New-Item -ItemType Directory .construction",
                    "Set-Content -Path .construction\\skills\\x\\a.json -Value '{}'",
                    "Copy-Item .construction\\schedules\\A-601-1.tsv out.tsv",
                    "Copy-Item -Recurse .construction\\spec_text .construction\\skills\\spec_text",
                    "Move-Item .construction\\skills\\x\\outbox\\a.json .construction\\skills\\x\\sent\\",
                    "Remove-Item -Recurse .construction\\skills\\x\\pages", "'x' | Out-File report.md",
                    "Get-Content .construction\\INDEX.md", "Remove-Item C:\\Temp\\x.png",
                    "powershell -File .construction\\crop.ps1 A-101 0.1 0.1 0.2 0.2"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(pwsh(cmd))

    def test_backslash_paths_under_skills_are_allowed(self):
        # PowerShell's escape is the backtick: a backslash is a path separator, so these write under skills\.
        for cmd in ("construction-python scripts\\pdf\\rasterize_page.py a.pdf 1 --output .construction\\skills\\x\\p.png",
                    "echo x > .construction\\skills\\x\\b.txt",
                    "construction-python x.py --output .construction\\skills\\x\\p.png"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(pwsh(cmd))
        self.assertIsNone(rules.decide(
            "PowerShell", {"command": r"construction-python x.py --output .construction\skills\x\p.png"}, "C:/proj"))

    def test_backslash_paths_outside_skills_are_refused(self):
        for cmd in ("echo x > .construction\\tags.tsv",
                    "construction-python x.py --output .construction\\crops\\p.png",
                    "Copy-Item a.png .construction\\index\\"):
            with self.subTest(cmd=cmd):
                self.assertEqual(pwsh(cmd), rules.AGENTCM_DATA)

    def test_backslash_query_scripts_are_refused(self):
        for cmd in ("& .construction\\query.ps1 'select 1'", ".\\.construction\\query.ps1",
                    "powershell -File .construction\\query.ps1", "& C:\\Jobs\\MS\\.construction\\query.ps1 'select 1'"):
            with self.subTest(cmd=cmd):
                self.assertEqual(pwsh(cmd), rules.DATABASE)

    def test_bash_does_not_read_powershell_aliases(self):
        # In Git Bash a backslash escapes: this removes `.constructiontags.tsv`, not AgentCM's file.
        self.assertIsNone(bash("rm .construction\\tags.tsv"))


class TheHook(unittest.TestCase):
    """The script as Claude Code runs it: JSON on stdin, a deny on stdout or nothing, always exit 0."""

    def run_hook(self, event, project_dir, **env):
        environ = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", rules.OFF)}
        environ.update(env)
        if project_dir is not None:
            environ["CLAUDE_PROJECT_DIR"] = project_dir
        payload = event if isinstance(event, str) else json.dumps(event)
        return subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True, env=environ)

    def event(self, folder, tool="Bash", **tool_input):
        return {"hook_event_name": "PreToolUse", "cwd": folder, "tool_name": tool,
                "tool_input": tool_input or {"command": 'python3 -c "print(1)"'}}

    def test_denies_in_an_agentcm_project(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction", "sheets"))
            done = self.run_hook(self.event(d), d)
            self.assertEqual(done.returncode, 0)
            out = json.loads(done.stdout)["hookSpecificOutput"]
            self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
            self.assertEqual(out["permissionDecisionReason"], rules.PY_INLINE)

    def test_denies_in_a_flat_file_project_set_up_by_project_setup(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "CLAUDE.md").write_text("# Job\n\n## Construction Project Context\n", encoding="utf-8")
            done = self.run_hook(self.event(d, "Bash", command="python3 -c 1"), d)
            self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"], rules.PY_INLINE)

    def test_the_folder_claude_is_in_counts_too(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            self.assertIn("deny", self.run_hook(self.event(d), home).stdout)

    def test_silent_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "CLAUDE.md").write_text("# A web app\n", encoding="utf-8")
            done = self.run_hook(self.event(d, "Bash", command="python3 -c 1"), d)
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_silent_when_turned_off(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            done = self.run_hook(self.event(d), d, **{rules.OFF: "1"})
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_allowed_call_prints_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            done = self.run_hook(self.event(d, "Bash", command="ls .construction"), d)
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_bad_input_lets_the_call_through(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            done = self.run_hook("not json", d)
            self.assertEqual((done.returncode, done.stdout), (0, ""))


def _git_bash():
    """The bash Claude Code runs hook commands with: Git Bash on Windows (never WSL's bash.exe), bash elsewhere."""
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles", "C:\\Program Files"), "C:\\Program Files"):
            candidate = Path(base, "Git", "bin", "bash.exe")
            if candidate.is_file():
                return str(candidate)
        return None
    return shutil.which("bash")


class HooksJson(unittest.TestCase):
    def hook(self):
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        (entry,) = config["hooks"]["PreToolUse"]
        (hook,) = entry["hooks"]
        return entry, hook

    def test_the_plugin_registers_the_hook(self):
        entry, hook = self.hook()
        self.assertEqual(set(entry["matcher"].split("|")), {"Write", "Edit", "MultiEdit", "NotebookEdit",
                                                            "Bash", "PowerShell"})
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/hooks/project_rules.py", hook["command"])
        self.assertIn("CONSTRUCTION_SKILLS_NO_BOOTSTRAP=1", hook["command"])  # never wait on the venv's first build
        self.assertEqual(hook["onFailure"], "continue")  # a broken hook never blocks work

    def test_no_python_is_silent_and_allows(self):
        """With no Python anywhere, the command exits 0 and prints nothing, so Claude Code shows no hook error on
        every call. The command runs as Claude Code runs it: through bash, with the plugin root and a home that has no
        toolkit venv, and a PATH that has bash's own tools but no Python."""
        shell = _git_bash()
        if not shell:
            self.skipTest("no Git Bash")
        _, hook = self.hook()
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            bin_dir = os.path.dirname(shell)
            usr_bin = os.path.normpath(os.path.join(bin_dir, "..", "usr", "bin"))
            env = {"PATH": os.pathsep.join(p for p in (bin_dir, usr_bin) if os.path.isdir(p)),
                   "HOME": home, "USERPROFILE": home, "CLAUDE_PLUGIN_ROOT": ROOT.as_posix(), "CLAUDE_PROJECT_DIR": d,
                   "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            event = json.dumps({"hook_event_name": "PreToolUse", "cwd": d, "tool_name": "Bash",
                                "tool_input": {"command": "python3 -c 1"}})
            probe = subprocess.run([shell, "-c", "command -v python3 python py || true"], capture_output=True,
                                   text=True, env=env)
            if probe.stdout.strip():
                self.skipTest(f"a Python is on bash's own PATH: {probe.stdout.strip()}")
            done = subprocess.run([shell, "-c", hook["command"]], input=event, capture_output=True, text=True, env=env)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
