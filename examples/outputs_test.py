"""Functional tests for rules_kicad outputs."""

import csv
import os
import unittest
import zipfile


class RulesKicadOutputsTest(unittest.TestCase):

    def _rloc(self, relpath: str) -> str:
        srcdir = os.environ.get("TEST_SRCDIR", "")
        workspace = os.environ.get("TEST_WORKSPACE", "_main")
        candidate = os.path.join(srcdir, workspace, relpath)
        if os.path.exists(candidate):
            return candidate
        return relpath

    def test_comet_gerbers_zip(self):
        zip_path = self._rloc("examples/comet_gerbers.zip")
        self.assertTrue(os.path.exists(zip_path))
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            exts = {os.path.splitext(n)[1].lower() for n in names}
            self.assertIn(".gtl", exts)
            self.assertIn(".gbl", exts)
            self.assertIn(".gko", exts)
            self.assertIn(".drl", exts)

    def test_comet_bom_and_cpl(self):
        bom_path = self._rloc("examples/comet_bom.csv")
        with open(bom_path, "r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 5)
        designators = [ref for r in rows for ref in r["Designator"].split(",")]
        self.assertIn("U1", designators)
        u1 = next(r for r in rows if r["Designator"] == "U1")
        self.assertEqual(u1["LCSC Part Number"], "C45874")

        cpl_path = self._rloc("examples/comet_cpl.csv")
        with open(cpl_path, "r", encoding="utf-8") as f:
            cpl_rows = list(csv.DictReader(f))
        self.assertCountEqual([r["Designator"] for r in cpl_rows], designators)
        # The crystal X1 sits at 90 degrees, and comet_parts.csv offsets it by +1.
        x1 = next(r for r in cpl_rows if r["Designator"] == "X1")
        self.assertEqual(x1["Rotation"], "91.0")

    def test_step_and_render_outputs(self):
        step_path = self._rloc("examples/demo_donut_step.step")
        self.assertGreater(os.path.getsize(step_path), 500)
        with open(step_path, "r", encoding="utf-8", errors="ignore") as f:
            header = f.read(64)
        self.assertIn("ISO-10303-21", header)

        png_path = self._rloc("examples/demo_donut_render.png")
        self.assertGreater(os.path.getsize(png_path), 1000)
        with open(png_path, "rb") as f:
            magic = f.read(8)
        self.assertEqual(magic, b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
