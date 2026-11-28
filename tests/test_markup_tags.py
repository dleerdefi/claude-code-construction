"""markup_tags.py: with --box, items come as sheet positions (0 to 1) and are placed on a crop of that box by the
crop's own size, so no run needs to measure the image (a 2026-10-28 tag-audit run read the crops' sizes with inline
Python, which the skill's rules forbid). Without --box the items are pixels, as before."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "tag-audit-and-takeoff" / "scripts"
SCRIPT = SCRIPTS / "markup_tags.py"
sys.path.insert(0, str(SCRIPTS))

import markup_tags as m  # noqa: E402


class ToPixels(unittest.TestCase):
    def test_a_sheet_position_lands_where_the_crop_shows_it(self):
        # a crop of the sheet's right quarter, top half, 400 x 300 pixels
        box, size = (0.75, 0.0, 0.25, 0.5), (400, 300)
        (p,) = m.to_pixels([{"x": 0.8125, "y": 0.25, "label": "STAIR 107"}], box, size)
        self.assertEqual((p["x"], p["y"], p["label"]), (100, 150, "STAIR 107"))

    def test_a_box_shape_scales_its_width_and_height(self):
        (p,) = m.to_pixels([{"x": 0.75, "y": 0.0, "shape": "box", "width": 0.025, "height": 0.05}],
                           (0.75, 0.0, 0.25, 0.5), (400, 300))
        self.assertEqual((p["x"], p["y"], p["width"], p["height"]), (0, 0, 40, 30))

    def test_an_item_outside_the_box_is_refused(self):
        # the tag sits in the top half; recorded against the crop of the bottom half, it is outside that box
        with self.assertRaises(ValueError) as e:
            m.to_pixels([{"x": 0.83, "y": 0.31, "label": "STAIR 107"}], (0.75, 0.5, 0.25, 0.5), (400, 300))
        self.assertIn("outside", str(e.exception))


class Script(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        self.d = Path(tempfile.mkdtemp())
        self.base = self.d / "A-101_0.75_0_0.25_0.5.png"
        Image.new("RGB", (400, 300), "white").save(self.base)

    def run_it(self, items, *extra):
        f = self.d / "items.json"
        f.write_text(json.dumps(items), encoding="utf-8")
        out = self.d / "marked.png"
        r = subprocess.run([sys.executable, str(SCRIPT), "--base", str(self.base), "--items", str(f),
                            "--output", str(out), *extra], capture_output=True, text=True)
        return r, out

    def test_with_box_the_mark_is_drawn_at_the_sheet_position(self):
        from PIL import Image
        r, out = self.run_it([{"x": 0.8125, "y": 0.25, "label": "STAIR 107"}], "--box", "0.75", "0", "0.25", "0.5")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 items marked", r.stdout)
        img = Image.open(out)
        self.assertNotEqual(img.getpixel((100, 150 - 20)), (255, 255, 255))  # the circle's top edge, radius 20
        self.assertEqual(img.getpixel((100, 150)), (255, 255, 255))         # its centre stays clear

    def test_with_box_an_item_outside_it_exits_2_and_writes_nothing(self):
        r, out = self.run_it([{"x": 0.83, "y": 0.81}], "--box", "0.75", "0", "0.25", "0.5")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("outside", r.stdout + r.stderr)
        self.assertFalse(out.exists())

    def test_without_box_items_are_pixels_as_before(self):
        from PIL import Image
        r, out = self.run_it([{"x": 200, "y": 100}])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotEqual(Image.open(out).getpixel((200, 100 - 20)), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
