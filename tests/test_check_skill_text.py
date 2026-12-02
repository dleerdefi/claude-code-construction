"""dev/check_skill_text.py: every path a skill names resolves, and each skill has one script allowlist."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))

import check_skill_text as cst  # noqa: E402

GOOD_SKILL = """---
name: a
---
# A

Read `${CLAUDE_PLUGIN_ROOT}/reference/agentcm-mode.md`, then `references/notes.md`, then
`${CLAUDE_SKILL_DIR}/references/notes.md`. Working data goes to `.construction/skills/a/scripts/`.
A placeholder such as `references/<name>.md` or `${CLAUDE_PLUGIN_ROOT}/scripts/{tool}.py` is not a path.

## Allowed Scripts

- `${CLAUDE_PLUGIN_ROOT}/bin/construction-python`
- `${CLAUDE_PLUGIN_ROOT}/scripts/pdf/pdf_text.py` — page text
- `scripts/export.py` — the workbook

```bash
"${CLAUDE_PLUGIN_ROOT}/bin/construction-python" "${CLAUDE_PLUGIN_ROOT}/scripts/pdf/pdf_text.py" a.pdf
"${CLAUDE_PLUGIN_ROOT}/bin/construction-python" "${CLAUDE_SKILL_DIR}/scripts/export.py" --out x.xlsx
```

## Gotchas

- Do not write helper scripts; `scripts/export.py` does the arithmetic.
"""

FILES = {
    "reference/agentcm-mode.md": "x\n",
    "scripts/pdf/pdf_text.py": "",
    "bin/construction-python": "",
    "skills/a/references/notes.md": "See `references/notes.md` and `${CLAUDE_PLUGIN_ROOT}/scripts/pdf/pdf_text.py`.\n",
    "skills/a/scripts/export.py": "",
}


def tree(files):
    d = tempfile.TemporaryDirectory()
    for rel, text in files.items():
        p = Path(d.name) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return d


def with_skill(text, extra=None, name="a"):
    files = dict(FILES)
    files[f"skills/{name}/SKILL.md"] = text
    files.update(extra or {})
    return tree(files)


class Paths(unittest.TestCase):
    def test_good_folder_is_clean(self):
        with with_skill(GOOD_SKILL) as d:
            self.assertEqual(cst.path_findings(Path(d)), [])
            self.assertEqual(cst.allowlist_findings(Path(d)), [])
            self.assertEqual(cst.main([d]), 0)

    def test_a_missing_reference_is_found(self):
        with with_skill(GOOD_SKILL.replace("references/notes.md`, then", "references/gone.md`, then")) as d:
            found = [(rel, path) for rel, _, path in cst.path_findings(Path(d))]
            self.assertEqual(found, [("skills/a/SKILL.md", "references/gone.md")])
            self.assertEqual(cst.main([d]), 1)

    def test_bare_plugin_reference_resolves_in_the_skill_folder_and_fails(self):
        with with_skill(GOOD_SKILL.replace("`${CLAUDE_PLUGIN_ROOT}/reference/agentcm-mode.md`",
                                           "`reference/agentcm-mode.md`")) as d:
            found = [path for _, _, path in cst.path_findings(Path(d))]
            self.assertEqual(found, ["reference/agentcm-mode.md"])

    def test_another_skills_references_need_the_plugin_root(self):
        text = GOOD_SKILL + "\nRead pe-review's `references/rules.md`.\n"
        with with_skill(text, {"skills/pe-review/references/rules.md": "x\n"}) as d:
            self.assertEqual([p for _, _, p in cst.path_findings(Path(d))], ["references/rules.md"])
        text = GOOD_SKILL + "\nRead `${CLAUDE_PLUGIN_ROOT}/skills/pe-review/references/rules.md`.\n"
        with with_skill(text, {"skills/pe-review/references/rules.md": "x\n"}) as d:
            self.assertEqual(cst.path_findings(Path(d)), [])

    def test_plugin_root_and_skill_dir_paths_are_checked(self):
        text = GOOD_SKILL + "\nRun `${CLAUDE_PLUGIN_ROOT}/scripts/gone.py` and `${CLAUDE_SKILL_DIR}/scripts/gone2.py`.\n"
        with with_skill(text) as d:
            self.assertEqual(sorted(p for _, _, p in cst.path_findings(Path(d))),
                             ["${CLAUDE_PLUGIN_ROOT}/scripts/gone.py", "${CLAUDE_SKILL_DIR}/scripts/gone2.py"])

    def test_a_rooted_path_without_the_variable_fails(self):
        # A path that lost its ${CLAUDE_PLUGIN_ROOT} reads from the filesystem root, where it never exists.
        text = GOOD_SKILL + "\nRead `/skills/pe-review/references/rules.md` and `/reference/agentcm-mode.md`.\n"
        with with_skill(text, {"skills/pe-review/references/rules.md": "x\n"}) as d:
            self.assertEqual([p for _, _, p in cst.path_findings(Path(d))],
                             ["/skills/pe-review/references/rules.md", "/reference/agentcm-mode.md"])

    def test_reference_files_are_checked(self):
        with with_skill(GOOD_SKILL, {"skills/a/references/notes.md": "See `references/missing.md`.\n"}) as d:
            self.assertEqual([(r, p) for r, _, p in cst.path_findings(Path(d))],
                             [("skills/a/references/notes.md", "references/missing.md")])

    def test_code_blocks_are_checked(self):
        text = GOOD_SKILL.replace('"${CLAUDE_SKILL_DIR}/scripts/export.py"', '"${CLAUDE_SKILL_DIR}/scripts/gone.py"')
        with with_skill(text) as d:
            self.assertIn("${CLAUDE_SKILL_DIR}/scripts/gone.py", [p for _, _, p in cst.path_findings(Path(d))])


class Allowlists(unittest.TestCase):
    def test_two_allowlists_are_found(self):
        text = GOOD_SKILL + "\n### Allowed scripts\n\n- `scripts/export.py`\n"
        with with_skill(text) as d:
            self.assertEqual([why for _, why in cst.allowlist_findings(Path(d))], ["2 allowlists (at most 1)"])

    def test_a_skill_that_runs_scripts_needs_one(self):
        text = GOOD_SKILL.replace("## Allowed Scripts", "## Scripts")
        with with_skill(text) as d:
            self.assertEqual([why for _, why in cst.allowlist_findings(Path(d))],
                             ["runs scripts in its code blocks but has no Allowed scripts list"])

    def test_every_script_run_is_listed(self):
        text = GOOD_SKILL.replace("- `scripts/export.py` — the workbook\n", "")
        with with_skill(text) as d:
            self.assertEqual([why for _, why in cst.allowlist_findings(Path(d))],
                             ["runs ${CLAUDE_SKILL_DIR}/scripts/export.py, which its Allowed scripts list leaves out"])

    def test_the_heading_inside_a_rules_block_counts(self):
        text = GOOD_SKILL.replace("## Allowed Scripts", "## Rules\n\n### Allowed scripts")
        with with_skill(text) as d:
            self.assertEqual(cst.allowlist_findings(Path(d)), [])

    def test_gotchas_naming_a_script_are_not_an_allowlist(self):
        # The Gotchas line above names scripts/export.py; it neither counts as a second list nor as a run.
        with with_skill(GOOD_SKILL) as d:
            self.assertEqual(cst.allowlist_findings(Path(d)), [])

    def test_a_skill_that_runs_nothing_needs_none(self):
        with with_skill("---\nname: a\n---\n# A\n\nRead `references/notes.md`.\n") as d:
            self.assertEqual(cst.allowlist_findings(Path(d)), [])

    def test_construction_guide_and_project_setup_are_exempt(self):
        text = GOOD_SKILL.replace("## Allowed Scripts", "## Scripts")
        for name in ("construction-guide", "project-setup"):
            with self.subTest(name=name):
                extra = {f"skills/{name}/references/notes.md": "x\n", f"skills/{name}/scripts/export.py": ""}
                with with_skill(text.replace("name: a", f"name: {name}"), extra, name=name) as d:
                    self.assertEqual(cst.allowlist_findings(Path(d)), [])
        self.assertEqual(set(cst.EXEMPT), {"construction-guide", "project-setup"})
        self.assertTrue(all(why.strip() for why in cst.EXEMPT.values()))


class TheRepo(unittest.TestCase):
    def test_the_repo_is_clean(self):
        self.assertEqual(cst.path_findings(ROOT), [])
        self.assertEqual(cst.allowlist_findings(ROOT), [])


if __name__ == "__main__":
    unittest.main()
