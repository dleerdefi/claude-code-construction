"""schedule_gaps.py: the plan-against-schedule report from AgentCM's files, matched on kind and code together."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "tag-audit-and-takeoff" / "scripts"
SCRIPT = SCRIPTS / "schedule_gaps.py"
REPORT = Path(".construction") / "skills" / "tag-audit-and-takeoff" / "schedule_gaps.md"

HEAD = "id\tkind\tsheet\tx\ty\tview\thow\ttext"
INDEX = """# AgentCM agent index: Test

## Schedules and legends (3)

| File | Sheet | Kind | Title | Rows | From | schedule_id |
|---|---|---|---|---|---|---|
| schedules/A-901-1.tsv | A-901 | door | DOOR SCHEDULE | 3 | ingested | 00000000-0000-0000-0000-000000000001 |
| schedules/A-902-1.tsv | A-902 | room | ROOM FINISH SCHEDULE | 2 | ingested | 00000000-0000-0000-0000-000000000002 |
| schedules/P-901-1.tsv | P-901 | fixture | PLUMBING FIXTURE SCHEDULE | 1 | ingested | 00000000-0000-0000-0000-000000000003 |
"""
SCHEDULES = {
    "A-901-1.tsv": "# A-901 DOOR SCHEDULE schedule_id=00000000-0000-0000-0000-000000000001\nrow\tMARK\tSIZE\n"
                   "1\tD-901\t3'-0\"\n2\tD-902\t3'-0\"\n3\tD-903\t3'-0\"\n4\tD-904\t3'-0\"\n5\tD-905\t3'-0\"\n",
    "A-902-1.tsv": "# A-902 ROOM FINISH SCHEDULE schedule_id=00000000-0000-0000-0000-000000000002\nrow\tROOM\tNAME\n"
                   "1\tD-905\tVESTIBULE\n2\tR-901\tOFFICE\n",
    "P-901-1.tsv": "# P-901 PLUMBING FIXTURE SCHEDULE schedule_id=00000000-0000-0000-0000-000000000003\nrow\tMARK\tTYPE\n"
                   "1\tWC-901\tWATER CLOSET\n",
}
SHEET_TSV = ("x\ty\tw\th\tsource\ttag\thow\tlabel\tpara\tview\tzone\ttext\n"
             "0.400\t0.300\t0.030\t0.010\tocr\tdoor_tag\tpending\t-\tp4\t-\t-\tD-903\n"
             "0.500\t0.300\t0.030\t0.010\tocr\troom_tag\tpending\t-\tp5\t-\t-\tD-904\n")


def line(code, kind, how, sheet="A-101", x="0.100", y="0.100"):
    if how == "schedule":
        x = y = "-"
    return "\t".join([code, kind, sheet, x, y, "-", how, code])


# Doors: D-901 accepted; D-902 accepted with kind "-"; D-903 pending as a door tag; D-904 pending only as a room
# tag (not a door's); D-905 also a scheduled room, text under both kinds and an accepted room tag; D-906 a door
# tag in no list. Rooms: R-901 scheduled, nothing else. Plumbing: WC-901 scheduled as fixture, accepted as
# plumbing_fixture. Grid: an accepted grid line, a kind with no schedule.
FULL = [
    line("D-901", "door", "schedule", "A-901"), line("D-901", "door", "accepted"),
    line("D-902", "door", "schedule", "A-901"), line("D-902", "-", "accepted"),
    line("D-903", "door", "schedule", "A-901"),
    line("D-904", "door", "schedule", "A-901"),
    line("D-905", "door", "schedule", "A-901"), line("D-905", "room", "schedule", "A-902"),
    line("D-905", "door", "text", "A-102"), line("D-905", "room", "text", "A-102"),
    line("D-905", "room", "accepted", "A-103"),
    line("D-906", "door", "accepted", "A-104"),
    line("R-901", "room", "schedule", "A-902"),
    line("WC-901", "fixture", "schedule", "P-901"), line("WC-901", "plumbing_fixture", "accepted", "P-101"),
    line("9", "grid", "accepted", "S-101"), line("10", "grid", "accepted", "S-101"),
]


class ScheduleGaps(unittest.TestCase):
    def project(self, lines, index=INDEX, schedules=SCHEDULES, sheets=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        c = root / ".construction"
        (c / "schedules").mkdir(parents=True)
        (c / "sheets").mkdir()
        (c / "project.yaml").write_text("contract_version: 2\n", encoding="utf-8")
        (c / "INDEX.md").write_text(index, encoding="utf-8")
        for name, text in schedules.items():
            (c / "schedules" / name).write_text(text, encoding="utf-8")
        for name, text in (sheets if sheets is not None else {"A-101.tsv": SHEET_TSV}).items():
            (c / "sheets" / name).write_text(text, encoding="utf-8")
        if lines is not None:
            (c / "tags.tsv").write_text("\n".join([HEAD] + lines) + ("\n" if lines else ""), encoding="utf-8")
        return root

    def run_script(self, root):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        out = subprocess.run([sys.executable, str(SCRIPT), "--project", str(root)], capture_output=True, text=True,
                             encoding="utf-8", env=env)
        report = root / REPORT
        return out, report.read_text(encoding="utf-8") if report.is_file() else None

    def analyse(self, root):
        sys.path.insert(0, str(SCRIPTS))
        try:
            import schedule_gaps
        finally:
            sys.path.remove(str(SCRIPTS))
        return schedule_gaps.analyse(root / ".construction")

    def states(self, data, kind):
        return {e["code"]: e["state"] for e in data["kinds"][kind]["scheduled"]}

    def test_script_exists_and_writes_the_report(self):
        out, report = self.run_script(self.project(FULL))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIsNotNone(report)
        self.assertIn("Finding nothing proves nothing", report)
        self.assertIn("check each code of list 1 on the drawings", report.lower())

    def test_report_says_once_where_a_scheduled_code_comes_from(self):
        _, report = self.run_script(self.project(FULL))
        self.assertEqual(report.count(
            "A scheduled code comes from a list a person confirmed in AgentCM, or from a schedule-extractor run that "
            "nobody reviewed there. AgentCM's files don't say which, so check the code against the drawing before "
            "relying on it."), 1)

    def test_scheduled_with_no_tag_is_not_found_in_the_index(self):
        data = self.analyse(self.project(FULL))
        self.assertEqual(self.states(data, "room")["R-901"], "not found in AgentCM's index")

    def test_text_only_says_when_another_kind_schedules_the_code(self):
        data = self.analyse(self.project(FULL))
        entry = next(e for e in data["kinds"]["door"]["scheduled"] if e["code"] == "D-905")
        self.assertEqual(entry["state"], "found as text only")
        self.assertEqual(entry["also_scheduled_as"], ["room"])

    def test_tagged_is_counted_not_listed(self):
        root = self.project(FULL)
        data = self.analyse(root)
        self.assertEqual(self.states(data, "door")["D-901"], "accepted")
        _, report = self.run_script(root)
        self.assertNotIn("D-901", report)

    def test_pending_of_the_kind_type_only(self):
        data = self.analyse(self.project(FULL))
        self.assertEqual(self.states(data, "door")["D-903"], "pending, not accepted")
        # D-904 is pending as a room tag, not a door tag: the door stays not found
        self.assertEqual(self.states(data, "door")["D-904"], "not found in AgentCM's index")

    def test_accepted_with_kind_not_set(self):
        data = self.analyse(self.project(FULL))
        self.assertEqual(self.states(data, "door")["D-902"], "accepted, kind not set")

    def test_scheduled_door_that_is_an_accepted_room_stays_in_list_one(self):
        root = self.project(FULL)
        data = self.analyse(root)
        self.assertEqual(self.states(data, "room")["D-905"], "accepted")
        self.assertEqual(self.states(data, "door")["D-905"], "found as text only")
        _, report = self.run_script(root)
        door = report.split("## door", 1)[1].split("\n## ", 1)[0]
        self.assertIn("D-905", door.split("### 1.", 1)[1].split("### 2.", 1)[0])

    def test_tag_in_no_list(self):
        root = self.project(FULL)
        data = self.analyse(root)
        self.assertEqual([(t["code"], t["sheet"]) for t in data["kinds"]["door"]["unlisted"]], [("D-906", "A-104")])
        _, report = self.run_script(root)
        door = report.split("## door", 1)[1].split("\n## ", 1)[0]
        self.assertIn("D-906 (A-104)", door.split("### 2.", 1)[1])

    def test_fixture_is_plumbing_fixture(self):
        data = self.analyse(self.project(FULL))
        self.assertNotIn("fixture", data["kinds"])
        self.assertEqual(self.states(data, "plumbing_fixture")["WC-901"], "accepted")
        self.assertEqual(data["kinds"]["plumbing_fixture"]["unlisted"], [])

    def test_grouped_by_schedule_as_index_names_it(self):
        _, report = self.run_script(self.project(FULL))
        self.assertIn("DOOR SCHEDULE (A-901)", report)
        self.assertIn("ROOM FINISH SCHEDULE (A-902)", report)

    def test_doors_and_rooms_first(self):
        _, report = self.run_script(self.project(FULL))
        heads = [l[3:] for l in report.splitlines() if l.startswith("## ")]
        self.assertEqual(heads[:2], ["door", "room"])

    def test_kind_with_no_schedule_gives_totals_and_the_line(self):
        root = self.project(FULL)
        _, report = self.run_script(root)
        grid = report.split("## grid", 1)[1].split("\n## ", 1)[0]
        self.assertIn("2 accepted tags", grid)
        self.assertIn("no schedule codes of this kind in AgentCM's tags.tsv", grid)
        self.assertNotIn("no schedule of this kind", report)
        self.assertNotIn("### ", grid)
        self.assertNotIn("10 (S-101)", grid)

    def test_kind_with_a_schedule_and_no_tags_gives_the_line(self):
        lines = [line(c, "window", "schedule", "A-903") for c in ("W-901", "W-902")]
        _, report = self.run_script(self.project(lines))
        window = report.split("## window", 1)[1].split("\n## ", 1)[0]
        self.assertIn("2 scheduled", window)
        self.assertIn("no accepted tags of this kind yet: 2 scheduled codes not found in AgentCM's index; "
                      "review this kind's tags in AgentCM first", window)
        self.assertNotIn("W-901", window)

    def test_no_accepted_tags_collapses_not_found_and_lists_the_text_hit(self):
        lines = [line(c, "window", "schedule", "A-903") for c in ("W-901", "W-902", "W-903")]
        lines.append(line("W-902", "window", "text", "A-102"))
        _, report = self.run_script(self.project(lines))
        window = report.split("## window", 1)[1].split("\n## ", 1)[0]
        self.assertIn("no accepted tags of this kind yet: 2 scheduled codes not found in AgentCM's index; "
                      "review this kind's tags in AgentCM first", window)
        self.assertIn("- W-902: found as text only", window)
        self.assertNotIn("W-901", window)
        self.assertNotIn("W-903", window)

    def test_multi_word_pending_text_marks_the_room_not_the_door(self):
        lines = [line("101", "room", "schedule", "A-902"), line("101", "door", "schedule", "A-901")]
        sheet = SHEET_TSV.splitlines()[0] + "\n0.4\t0.3\t0.06\t0.01\tocr\troom_tag\tpending\t-\tp4\t-\t-\t101 OFFICE\n"
        data = self.analyse(self.project(lines, sheets={"A-101.tsv": sheet}))
        self.assertEqual(self.states(data, "room")["101"], "pending, not accepted")
        self.assertEqual(self.states(data, "door")["101"], "not found in AgentCM's index")

    def test_pending_element_tag_marks_any_element_kind(self):
        lines = [line("X-901", "window", "schedule", "A-903"), line("X-901", "equipment", "schedule", "M-901")]
        sheet = SHEET_TSV.splitlines()[0] + "\n0.4\t0.3\t0.03\t0.01\tocr\telement_tag\tpending\t-\tp4\t-\t-\tX-901\n"
        data = self.analyse(self.project(lines, sheets={"A-101.tsv": sheet}))
        self.assertEqual(self.states(data, "window")["X-901"], "pending, not accepted")
        self.assertEqual(self.states(data, "equipment")["X-901"], "pending, not accepted")
        _, report = self.run_script(self.project(lines, sheets={"A-101.tsv": sheet}))
        self.assertIn("any one word of it equals the code", report)
        self.assertIn("matches a code of any element kind", report)

    def test_accepted_kind_not_set_matching_a_code_is_not_in_no_list(self):
        root = self.project(FULL + [line("D-990", "-", "accepted", "A-105")])
        data = self.analyse(root)
        self.assertEqual(self.states(data, "door")["D-902"], "accepted, kind not set")
        self.assertEqual([t["code"] for t in data["kinds"]["-"]["unlisted"]], ["D-990"])

    def test_empty_tags_tsv(self):
        for lines in ([], None):
            root = self.project(lines)
            if lines is None:
                (root / ".construction" / "tags.tsv").write_text("", encoding="utf-8")
            out, report = self.run_script(root)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("no identifiers", report.lower())
            self.assertIn("Finding nothing proves nothing", report)

    def test_no_schedule_lines_leaves_list_one_empty(self):
        lines = [line("D-906", "door", "accepted"), line("R-902", "room", "accepted"),
                 line("R-902", "room", "text", "A-102")]
        root = self.project(lines)
        data = self.analyse(root)
        self.assertEqual(sum(len(k["scheduled"]) for k in data["kinds"].values()), 0)
        self.assertEqual(sorted(t["code"] for k in data["kinds"].values() for t in k["unlisted"]), ["D-906", "R-902"])
        _, report = self.run_script(root)
        self.assertEqual(report.count("no schedule codes of this kind in AgentCM's tags.tsv"), 2)

    def unconfirmed_section(self, report):
        return report.split("## Schedule tables with no codes in AgentCM's tags.tsv", 1)[1].split("\n## ", 1)[0]

    def test_table_with_no_schedule_line_is_listed(self):
        index = (INDEX.replace("## Schedules and legends (3)", "## Schedules and legends (4)")
                 + "| schedules/A-905-1.tsv | A-905 | schedule | HARDWARE SCHEDULE | 4 | text | none |\n")
        root = self.project(FULL, index=index)
        self.assertEqual(self.analyse(root)["unconfirmed_tables"], [{"title": "HARDWARE SCHEDULE", "sheet": "A-905"}])
        _, report = self.run_script(root)
        section = self.unconfirmed_section(report)
        self.assertIn("HARDWARE SCHEDULE (A-905)", section)
        self.assertIn("Confirm schedule identifiers", section)
        self.assertIn("codes from one table and none from another", section)

    def test_table_on_a_sheet_with_schedule_lines_is_not_listed(self):
        root = self.project(FULL)
        self.assertEqual(self.analyse(root)["unconfirmed_tables"], [])
        _, report = self.run_script(root)
        section = self.unconfirmed_section(report)
        for title in ("DOOR SCHEDULE", "ROOM FINISH SCHEDULE", "PLUMBING FIXTURE SCHEDULE"):
            self.assertNotIn(title, section)


if __name__ == "__main__":
    unittest.main()
