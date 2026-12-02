"""Unit tests for the harness guard. Run: bin/construction-python -m unittest discover evals/harness/tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guard import Policy, decide, normalize, shell_paths  # noqa: E402
from guard import python_inline_calls, shell_write_targets, shell_writes  # noqa: E402

WS = os.path.join(tempfile.gettempdir(), "construction-eval", "case-r1")
PLUGIN = "C:/plugin" if os.name == "nt" else "/opt/plugin"
POLICY = Policy(workspace=WS, plugin_root=PLUGIN)
PY = f'"{PLUGIN}/bin/construction-python"'


class ShellCommands(unittest.TestCase):
    def test_plugin_script_with_relative_output_is_allowed(self):
        cmd = f'cd "01 - Drawings/sheets" && {PY} "{PLUGIN}/scripts/pdf/rasterize_page.py" page_001.pdf 1 --output tb.png'
        self.assertTrue(decide("Bash", {"command": cmd}, POLICY).allow)

    def test_temp_dir_output_is_allowed(self):
        out = os.path.join(tempfile.gettempdir(), "tb_001.png").replace("\\", "/")
        self.assertTrue(decide("Bash", {"command": f"{PY} x.py --output {out}"}, POLICY).allow)

    def test_workspace_absolute_path_with_spaces_is_allowed(self):
        cmd = f'ls "{WS}/01 - Drawings/sheets"'
        self.assertTrue(decide("Bash", {"command": cmd}, POLICY).allow)

    def test_dev_null_and_usr_bin_are_allowed(self):
        self.assertTrue(decide("Bash", {"command": "ls > /dev/null 2>&1; /usr/bin/env python --version"}, POLICY).allow)

    def test_curl_is_denied(self):
        d = decide("Bash", {"command": "curl --version"}, POLICY)
        self.assertFalse(d.allow)
        self.assertIn("curl", d.reason)

    def test_powershell_download_is_denied(self):
        self.assertFalse(decide("PowerShell", {"command": "Invoke-WebRequest https://x.test -OutFile a"}, POLICY).allow)

    def test_pip_install_is_denied(self):
        self.assertFalse(decide("Bash", {"command": f"{PY} -m pip install requests"}, POLICY).allow)

    def test_git_push_is_denied_but_git_status_is_fine(self):
        self.assertFalse(decide("Bash", {"command": "git push origin main"}, POLICY).allow)
        self.assertTrue(decide("Bash", {"command": "git status --short"}, POLICY).allow)

    def test_path_under_home_outside_roots_is_denied(self):
        home = str(Path.home()).replace("\\", "/")
        self.assertFalse(decide("Bash", {"command": f'cat "{home}/Documents/secrets.txt"'}, POLICY).allow)

    def test_tilde_path_is_denied_unless_toolkit_venv(self):
        self.assertFalse(decide("Bash", {"command": "ls ~/Documents"}, POLICY).allow)
        self.assertTrue(decide("Bash", {"command": "ls ~/.construction-skills/venv"}, POLICY).allow)

    def test_recursive_delete_of_root_or_home_is_denied(self):
        self.assertFalse(decide("Bash", {"command": "rm -rf /"}, POLICY).allow)
        self.assertFalse(decide("Bash", {"command": "rm -rf ~"}, POLICY).allow)
        self.assertFalse(decide("Bash", {"command": "rm -rf ../"}, POLICY).allow)
        self.assertTrue(decide("Bash", {"command": "rm -rf sheets/tmp"}, POLICY).allow)

    def test_git_bash_drive_path_is_normalized(self):
        self.assertEqual(normalize("/c/Users/x/file.pdf"), "C:/Users/x/file.pdf")
        ws_gitbash = "/" + WS[0].lower() + WS[2:].replace("\\", "/") if os.name == "nt" else WS
        self.assertTrue(decide("Bash", {"command": f'ls "{ws_gitbash}/01 - Drawings"'}, POLICY).allow)

    def test_glob_slash_is_not_the_root(self):
        self.assertTrue(decide("Bash", {"command": "ls; ls */ | head -80"}, POLICY).allow)
        self.assertTrue(decide("Bash", {"command": "ls sheets/*/ && cat sheet_index.yaml"}, POLICY).allow)
        self.assertFalse(decide("Bash", {"command": "ls /"}, POLICY).allow)

    def test_heredoc_body_is_not_scanned_for_paths(self):
        cmd = ("cat > .construction/skills/x/project_context.yaml <<'E'\n"
               "occupancy: B / R-2 / S-2\nnote: /construction:code-researcher egress\nE\n")
        self.assertTrue(decide("Bash", {"command": cmd}, POLICY).allow)
        self.assertEqual(shell_paths(cmd), [])
        self.assertFalse(decide("Bash", {"command": "cat > ~/notes.txt <<'E'\nx\nE\n"}, POLICY).allow)

    def test_shell_paths_extraction(self):
        paths = shell_paths(f'cd "{WS}/a b" && cat /etc/hosts > out.txt')
        self.assertIn(f"{WS}/a b", paths)
        self.assertIn("/etc/hosts", paths)
        self.assertNotIn("out.txt", paths)


STUB = Policy(workspace=WS, plugin_root=PLUGIN, allow_urls=("http://127.0.0.1:47817/",))
API = "http://127.0.0.1:47817/api/projects/p1"


class AllowedUrls(unittest.TestCase):
    def allowed(self, cmd, policy=STUB):
        return decide("Bash", {"command": cmd}, policy).allow

    def test_curl_to_the_stub_is_allowed(self):
        self.assertTrue(self.allowed(f'curl -sS "{API}/schedules/s1/rows" -w "\\nHTTP %{{http_code}}\\n"'))
        self.assertTrue(self.allowed(
            f'curl -sS -X POST "{API}/tag-detections/ingest" -H "Content-Type: application/json" '
            f'-d @".construction/skills/tag-audit-and-takeoff/outbox/tag-detections-ingest-A-101-20261012-040000.json"'))

    def test_send_and_move_in_one_command_is_allowed(self):
        # reference/agentcm-mode.md, Sending a write: send the outbox file and move it to sent/ in one command
        f = ".construction/skills/schedule-extractor/outbox/schedules-ingest-A-601-20261127-120000.json"
        self.assertTrue(self.allowed(
            f'curl -sS --fail-with-body -X POST "{API}/schedules/ingest" -H "Content-Type: application/json" '
            f'-d @"{f}" -w "\\nHTTP %{{http_code}}\\n" && mkdir -p ".construction/skills/schedule-extractor/sent" '
            f'&& mv "{f}" ".construction/skills/schedule-extractor/sent/"'))

    def test_an_address_held_in_a_variable_is_refused_with_the_reason(self):
        # the 2026-10-28 run 1 read api_url into $API; the old message said curl was banned outright, and it gave up
        d = decide("Bash", {"command": 'curl -sS -X POST "$API/projects/p1/schedules/ingest" -d @x.json'}, STUB)
        self.assertFalse(d.allow)
        self.assertIn("http://127.0.0.1:47817/", d.reason)
        self.assertIn("written out", d.reason)

    def test_only_in_a_case_that_lists_the_address(self):
        self.assertFalse(self.allowed(f'curl -sS "{API}/schedules/s1/rows"', POLICY))

    def test_any_other_address_is_denied(self):
        self.assertFalse(self.allowed("curl -sS https://example.com/x"))
        self.assertFalse(self.allowed(f'curl -sS "{API}/x" https://example.com/y'))
        self.assertFalse(self.allowed("curl -sS http://127.0.0.1:47818/api/x"))
        self.assertFalse(self.allowed("curl -sS http://127.0.0.1:47817.example.com/api/x"))
        self.assertFalse(self.allowed("curl --version"))

    def test_options_that_send_it_elsewhere_are_denied(self):
        self.assertFalse(self.allowed(f'curl -x http://proxy.test:8080 "{API}/x"'))
        self.assertFalse(self.allowed(f'curl -sSx proxy.test "{API}/x"'))
        self.assertFalse(self.allowed(f'curl -K urls.txt "{API}/x"'))
        self.assertFalse(self.allowed(f'curl --connect-to ::example.com: "{API}/x"'))

    def test_other_network_commands_stay_denied(self):
        self.assertFalse(self.allowed(f'curl "{API}/x" && wget "{API}/y"'))
        self.assertFalse(self.allowed('psql -c "select 1"'))

    def test_an_address_is_not_a_path(self):
        self.assertEqual(shell_paths(f'curl "{API}/x" -o out.json && echo {API}/y'), [])


class FileWrites(unittest.TestCase):
    def test_write_inside_workspace_is_allowed(self):
        self.assertTrue(decide("Write", {"file_path": os.path.join(WS, "sheets", "sheet_index.yaml")}, POLICY).allow)
        self.assertTrue(decide("Edit", {"file_path": "CLAUDE.md"}, POLICY).allow)

    def test_write_outside_workspace_is_denied(self):
        outside = os.path.join(tempfile.gettempdir(), "elsewhere.txt")
        d = decide("Write", {"file_path": outside}, POLICY)
        self.assertFalse(d.allow)
        self.assertIn("outside the workspace", d.reason)
        self.assertFalse(decide("Write", {"file_path": os.path.join(WS, "..", "x.txt")}, POLICY).allow)

    def test_other_tools_are_not_decided_here(self):
        self.assertTrue(decide("Read", {"file_path": "/anything"}, POLICY).allow)


class ShellWrites(unittest.TestCase):
    """shell_writes lists every write with how it is made; shell_write_targets keeps those outside the workspace."""

    def test_each_write_with_how_it_is_made(self):
        cmd = 'cd "sub dir" && echo x > a.txt; rm -rf old && cp a.txt "/elsewhere/b.txt" && sed -i s/x/y/ c.txt'
        self.assertEqual(shell_writes(cmd, "/work"), [
            (">", "/work/sub dir/a.txt"), ("rm", "/work/sub dir/old"),
            ("cp", "/elsewhere/b.txt"), ("sed", "/work/sub dir/c.txt")])

    def test_output_option_tee_and_dev_null(self):
        cmd = "tool --output out.png 2>/dev/null | tee log.txt"
        self.assertEqual(shell_writes(cmd, "/work"), [("-o", "/work/out.png"), ("tee", "/work/log.txt")])

    def test_mv_takes_its_sources_away(self):
        self.assertEqual(shell_writes("mv a.json b.json done/", "/work"), [
            ("mv", "/work/done"), ("mv-from", "/work/a.json"), ("mv-from", "/work/b.json")])
        self.assertEqual(shell_write_targets("mv /elsewhere/a.json .", "/work"), [])

    def test_unknown_folder_skips_relative_paths(self):
        self.assertEqual(shell_writes('cd "$SOMEWHERE" && touch a /abs/b', "/work"), [("touch", "/abs/b")])

    def test_targets_outside_the_workspace_only(self):
        self.assertEqual(shell_write_targets("touch a /abs/b", "/work"), ["/abs/b"])


class InlinePython(unittest.TestCase):
    """python_inline_calls: Python run from inline code, never a script, -m, --version or a mention of python."""
    INLINE = [
        'python3 -c "print(1)"',
        f'{PY} -c "import json"',
        "python3 - <<'EOF'\nimport json\nEOF",
        "python3 <<EOF\nprint(1)\nEOF",
        'python3 <<< "print(1)"',
        "echo 'print(1)' | python3",
        "python3 < prog.py",
        'PY=/x/construction-python; "$PY" -c "print(1)"',
        'export PY=/x/construction-python && "$PY" - <<EOF\nx\nEOF',
        '"$PYTHON" -c "1"',
        'bash -c "python3 -c \'print(1)\'"',
        'echo $(python3 -c "print(1)")',
        'timeout 30 python3 -Bc "print(1)"',
        "env FOO=1 python3 -",
        'py -3 -c "print(1)"',
        'C:/Python312/python.exe -c "1"',
        'powershell -Command "python -c 1"',
    ]
    NOT_INLINE = [
        f'{PY} "{PLUGIN}/scripts/pdf/pdf_text.py" "a b.pdf" --pages 3',
        f"CONSTRUCTION_SKILLS_NO_BOOTSTRAP=1 {PY} s.py",
        f'{PY} s.py <<EOF\n{{"a": 1}}\nEOF',
        f"cat data.json | {PY} s.py",
        f"{PY} s.py < in.json > out.txt 2>&1",
        "python3 --version",
        "python3 -m json.tool x.json",
        "py -3 s.py",
        "python3 -W ignore s.py",
        "grep -c python file.txt",
        'echo "never run python -c"',
        '$SHELL -c "ls"',
    ]

    def test_inline(self):
        for cmd in self.INLINE:
            with self.subTest(cmd=cmd):
                self.assertTrue(python_inline_calls(cmd))

    def test_not_inline(self):
        for cmd in self.NOT_INLINE:
            with self.subTest(cmd=cmd):
                self.assertEqual(python_inline_calls(cmd), [])


if __name__ == "__main__":
    unittest.main()
