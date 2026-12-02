"""merge_submittal_batches.py: the subagents' batch files become the items file, in place of jq."""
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


def write(d, name, data):
    (Path(d) / name).write_text(json.dumps(data), encoding="utf-8")


def items_file(d):
    return json.loads((Path(d) / "submittal_extraction_items.json").read_text(encoding="utf-8"))


class Merge(unittest.TestCase):
    def test_batches_merge_in_file_order(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "submittal_batch_02.json", [item("09 65 13", 1)])
            write(d, "submittal_batch_01.json", [item("03 30 00", 1), item("03 30 00", 2)])
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            got = items_file(d)
            self.assertEqual([i["submittal_no"] for i in got["submittal_items"]],
                             ["03 30 00-001", "03 30 00-002", "09 65 13-001"])
            self.assertEqual(got["project_info"], {})
            self.assertEqual(got["qa_sections"], [])
            self.assertIn("3 items", r.stdout)

    def test_the_items_file_is_kept_and_nothing_is_added_twice(self):
        # A resumed run: the items file already holds sequential work and an earlier merge of batch 01.
        with tempfile.TemporaryDirectory() as d:
            write(d, "submittal_extraction_items.json", {
                "project_info": {"project_name": "P"},
                "submittal_items": [item("01 33 00", 1), item("03 30 00", 1)],
                "qa_sections": [{"spec_section": "01 33 00"}],
            })
            write(d, "submittal_batch_01.json", [item("03 30 00", 1), item("03 30 00", 2)])
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            got = items_file(d)
            self.assertEqual([i["submittal_no"] for i in got["submittal_items"]],
                             ["01 33 00-001", "03 30 00-001", "03 30 00-002"])
            self.assertEqual(got["project_info"], {"project_name": "P"})
            self.assertEqual(got["qa_sections"], [{"spec_section": "01 33 00"}])

    def test_a_batch_that_is_not_an_array_is_refused_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "submittal_batch_01.json", [item("03 30 00", 1)])
            write(d, "submittal_batch_02.json", {"submittal_items": []})
            (Path(d) / "submittal_batch_03.json").write_text("[{", encoding="utf-8")
            r = run(d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("submittal_batch_02.json", r.stdout)
            self.assertIn("submittal_batch_03.json", r.stdout)
            self.assertFalse((Path(d) / "submittal_extraction_items.json").exists())

    def test_no_batch_files_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            r = run(d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("no submittal_batch_", r.stdout)


if __name__ == "__main__":
    unittest.main()
