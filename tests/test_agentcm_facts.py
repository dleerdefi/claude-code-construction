"""What dev/make_agentcm_cases.py writes into construction-guide's answer grader from xrefs.tsv's rows to A-102."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))

from agentcm_facts import references_text  # noqa: E402

HEADER = "from\tx\ty\tview\tkind\tto\tdetail\ttarget\thow\tfound\tcallout_kind\ttext"
CALLOUT = "A-101\t0.742\t0.120\t-\tcallout\tA-102\t5\tsheet\taccepted\tyes\tdetail\t5/A-102"
MENTION = "A-101\t0.050\t0.850\t-\tmention\tA-102\t5\tsheet\ttext\tyes\t-\tSEE 5/A-102"
LISTED = "G-001\t0.100\t0.160\t-\tlist\tA-102\t-\tsheet\ttext\t-\t-\tA-102"


def rows(*lines):
    return [l.split("\t") for l in lines]


class ReferencesText(unittest.TestCase):
    def test_a_drawing_list_entry_may_be_named_and_is_not_required(self):
        text = references_text(rows(CALLOUT, MENTION, LISTED))
        self.assertEqual(text,
                         '(A-101 (callout "5/A-102"); A-101 (mention "SEE 5/A-102")), each with its source in '
                         "AgentCM's files. It may also name G-001 (list \"A-102\"), a drawing list's entry for the "
                         "sheet, which lists every sheet and is not required.")

    def test_without_a_list_row_the_text_is_as_before(self):
        self.assertEqual(references_text(rows(CALLOUT, MENTION)),
                         '(A-101 (callout "5/A-102"); A-101 (mention "SEE 5/A-102")), each with its source in '
                         "AgentCM's files.")


if __name__ == "__main__":
    unittest.main()
