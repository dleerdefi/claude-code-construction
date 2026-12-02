"""scripts/hooks/project_rules.py: the PreToolUse hook refuses what the skills' rules forbid, in a construction project only."""
import json
import os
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


def bash(command, cwd=PROJECT):
    return rules.decide("Bash", {"command": command}, cwd)


class Reads(unittest.TestCase):
    PDF_PATH = f"{PROJECT}/01 - Drawings/A-101.PDF"

    def test_a_whole_pdf_is_refused(self):
        self.assertEqual(rules.decide("Read", {"file_path": self.PDF_PATH}, PROJECT), rules.PDF)

    def test_a_range_of_pages_is_refused(self):
        for pages in ("1-5", "2-3", "1,2", "", "all"):
            with self.subTest(pages=pages):
                self.assertEqual(rules.decide("Read", {"file_path": self.PDF_PATH, "pages": pages}, PROJECT), rules.PDF)

    def test_one_page_is_the_last_step_and_allowed(self):
        # construction-guide's step 4: one page, only when rasterize_page.py fails; the hook can't see that, so it allows it
        for pages in ("3", " 3 ", "3-3", 3):
            with self.subTest(pages=pages):
                self.assertIsNone(rules.decide("Read", {"file_path": self.PDF_PATH, "pages": pages}, PROJECT))

    def test_the_refusal_gives_the_order(self):
        for step in ("crop.sh", "pdf_text.py", "rasterize_page.py", '"pages": "3"'):
            with self.subTest(step=step):
                self.assertIn(step, rules.PDF)

    def test_other_files_are_read(self):
        for path in (".construction/INDEX.md", ".construction/skills/sheet-splitter/pages/p1.png", "notes.pdf.txt"):
            with self.subTest(path=path):
                self.assertIsNone(rules.decide("Read", {"file_path": f"{PROJECT}/{path}"}, PROJECT))


class FileTools(unittest.TestCase):
    def test_python_files_are_refused(self):
        for tool, key in (("Write", "file_path"), ("Edit", "file_path"), ("MultiEdit", "file_path")):
            with self.subTest(tool=tool):
                self.assertEqual(rules.decide(tool, {key: f"{PROJECT}/helper.py"}, PROJECT), rules.PY_FILE)

    def test_agentcm_data_is_refused(self):
        for path in (".construction/INDEX.md", ".construction/sheets/A-101.txt", ".construction/crops/A-101_0.1_0.1_0.2_0.2.png",
                     ".construction/project.yaml"):
            with self.subTest(path=path):
                self.assertEqual(rules.decide("Write", {"file_path": f"{PROJECT}/{path}"}, PROJECT), rules.AGENTCM_DATA)

    def test_corrections_go_through_the_script(self):
        path = f"{PROJECT}/.construction/skills/corrections.tsv"
        self.assertEqual(rules.decide("Edit", {"file_path": path}, PROJECT), rules.CORRECTIONS)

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
        ]
        for cmd in allowed:
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash(cmd))

    def test_inline_python_is_refused(self):
        for cmd in ('python3 -c "import fitz"', f"{PY} - <<'EOF'\nprint(1)\nEOF", "cat a.json | python3"):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.PY_INLINE)

    def test_python_written_from_the_shell_is_refused(self):
        for cmd in ("cat > helper.py <<'EOF'\nprint(1)\nEOF", "tee /home/pe/helper.py < x", "cp a.txt b.py",
                    "mv a.txt b.py"):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.PY_FILE)

    def test_agentcm_data_is_refused(self):
        for cmd in ("echo x >> .construction/tags.tsv", 'sed -i "s/A/B/" .construction/xrefs.tsv',
                    "rm -rf .construction", "rm -rf .construction/sheets", "mv .construction/INDEX.md old.md",
                    "cd .construction && touch INDEX.md", "cp crop.png .construction/crops/",
                    f'cd "{PROJECT}/01 - Drawings" && cp a.png ../.construction/index/'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.AGENTCM_DATA)

    def test_corrections_go_through_the_script(self):
        self.assertEqual(bash('printf "x\\n" >> .construction/skills/corrections.tsv'), rules.CORRECTIONS)
        self.assertIsNone(bash(f'{PY} "{PLUGIN}/scripts/corrections_append.py" --sheet A-101 --kind room --once'))

    def test_database_is_refused(self):
        for cmd in ('sh .construction/query.sh "select count(*) from tags"', "psql -c 'select 1'",
                    'powershell -File .construction/query.ps1 "select 1"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(bash(cmd), rules.DATABASE)

    def test_powershell_tool_too(self):
        self.assertEqual(rules.decide("PowerShell", {"command": 'python -c "1"'}, PROJECT), rules.PY_INLINE)

    def test_other_tools_are_not_decided(self):
        self.assertIsNone(rules.decide("Glob", {"pattern": "**/*.pdf"}, PROJECT))
        self.assertIsNone(rules.decide("Grep", {"pattern": "x", "path": f"{PROJECT}/.construction"}, PROJECT))


class TheHook(unittest.TestCase):
    """The script as Claude Code runs it: JSON on stdin, a deny on stdout or nothing, always exit 0."""

    def run_hook(self, event, project_dir, **env):
        environ = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", rules.OFF)}
        environ.update(env)
        if project_dir is not None:
            environ["CLAUDE_PROJECT_DIR"] = project_dir
        payload = event if isinstance(event, str) else json.dumps(event)
        return subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True, env=environ)

    def event(self, folder, tool="Read", **tool_input):
        return {"hook_event_name": "PreToolUse", "cwd": folder, "tool_name": tool,
                "tool_input": tool_input or {"file_path": os.path.join(folder, "set.pdf")}}

    def test_denies_in_an_agentcm_project(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction", "sheets"))
            done = self.run_hook(self.event(d), d)
            self.assertEqual(done.returncode, 0)
            out = json.loads(done.stdout)["hookSpecificOutput"]
            self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
            self.assertEqual(out["permissionDecisionReason"], rules.PDF)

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

    def test_one_page_of_a_pdf_is_let_through(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            done = self.run_hook(self.event(d, file_path=os.path.join(d, "set.pdf"), pages="7"), d)
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_bad_input_lets_the_call_through(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".construction"))
            done = self.run_hook("not json", d)
            self.assertEqual((done.returncode, done.stdout), (0, ""))


class HooksJson(unittest.TestCase):
    def test_the_plugin_registers_the_hook(self):
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        (entry,) = config["hooks"]["PreToolUse"]
        self.assertEqual(set(entry["matcher"].split("|")), {"Read", "Write", "Edit", "MultiEdit", "NotebookEdit",
                                                            "Bash", "PowerShell"})
        (hook,) = entry["hooks"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/hooks/project_rules.py", hook["command"])
        self.assertIn("CONSTRUCTION_SKILLS_NO_BOOTSTRAP=1", hook["command"])  # never wait on the venv's first build
        self.assertEqual(hook["onFailure"], "continue")  # a broken hook never blocks work


if __name__ == "__main__":
    unittest.main()
