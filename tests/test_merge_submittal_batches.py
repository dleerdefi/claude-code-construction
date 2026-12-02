"""merge_submittal_batches.py: a run's section files become its items file, in place of jq.

A run folder holds sections/<section>.json (one bare JSON array per spec section, `03-30-00.json` for 03 30 00,
written as each section is done) and submittal_extraction_items.json. A section already in the items file is
never merged again, so a merge after Step 3 rewrote the items adds nothing.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "submittal-log-generator" / "scripts"
          / "merge_submittal_batches.py")


def item(section, no, desc="Product data"):
    return {"spec_section": section, "submittal_no": f"{section}-{no:03d}", "description": desc}


def run(d):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), "--dir", str(d)], capture_output=True, text=True,
                          encoding="utf-8", env=env)


def section(d, name, data):
    p = Path(d) / "sections" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def write_items(d, doc):
    (Path(d) / "submittal_extraction_items.json").write_text(json.dumps(doc), encoding="utf-8")


def items_file(d):
    return json.loads((Path(d) / "submittal_extraction_items.json").read_text(encoding="utf-8"))


class Merge(unittest.TestCase):
    def test_section_files_merge_in_section_order(self):
        with tempfile.TemporaryDirectory() as d:
            section(d, "09-65-13.json", [item("09 65 13", 1)])
            section(d, "03-30-00.json", [item("03 30 00", 1), item("03 30 00", 2)])
            section(d, "01-10-00.json", [])
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            got = items_file(d)
            self.assertEqual([i["submittal_no"] for i in got["submittal_items"]],
                             ["03 30 00-001", "03 30 00-002", "09 65 13-001"])
            self.assertEqual(got["project_info"], {})
            self.assertEqual(got["qa_sections"], [])
            self.assertIn("3 items from 3 section files", r.stdout)

    def test_the_items_file_is_kept_and_a_section_in_it_is_not_merged_again(self):
        with tempfile.TemporaryDirectory() as d:
            write_items(d, {"project_info": {"project_name": "P"},
                            "submittal_items": [item("01 33 00", 1), item("03 30 00", 1)],
                            "qa_sections": [{"spec_section": "01 33 00"}]})
            section(d, "03-30-00.json", [item("03 30 00", 1), item("03 30 00", 2)])
            section(d, "05-12-00.json", [item("05 12 00", 1)])
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            got = items_file(d)
            self.assertEqual([i["submittal_no"] for i in got["submittal_items"]],
                             ["01 33 00-001", "03 30 00-001", "05 12 00-001"])
            self.assertEqual(got["project_info"], {"project_name": "P"})
            self.assertEqual(got["qa_sections"], [{"spec_section": "01 33 00"}])
            self.assertIn("03 30 00", r.stdout)

    def test_a_merge_after_step_3_renumbered_the_items_adds_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            section(d, "03-30-00.json", [item("03 30 00", 1), item("03 30 00", 2)])
            self.assertEqual(run(d).returncode, 0)
            got = items_file(d)
            # Step 3 renumbers: the same submittals, new numbers.
            for n, i in enumerate(got["submittal_items"], start=7):
                i["submittal_no"] = f"03 30 00-{n:03d}"
            write_items(d, got)
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(items_file(d), got)

    def test_a_section_file_that_is_not_an_array_is_refused_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            section(d, "03-30-00.json", [item("03 30 00", 1)])
            section(d, "04-20-00.json", {"submittal_items": []})
            section(d, "05-12-00.json", "[{")
            r = run(d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("04-20-00.json", r.stdout)
            self.assertIn("05-12-00.json", r.stdout)
            self.assertFalse((Path(d) / "submittal_extraction_items.json").exists())

    def test_no_section_files_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            r = run(d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("no sections/", r.stdout)


if __name__ == "__main__":
    unittest.main()
