"""Tests for BOM/CPL extraction."""

import unittest

from tools.bom import make_bom, parse_pcb_footprints

FIELDS_BOM = ["Designator", "Package", "Value"]
FIELDS_CPL = ["Designator", "Mid X", "Mid Y", "Rotation", "Layer"]


def _board(*footprints: str) -> str:
    return "(kicad_pcb (version 20240108)\n" + "\n".join(footprints) + "\n)"


def _fp(ref: str, value: str, attr: str = "smd", props: str = "", lib: str = "R:R_0603") -> str:
    return (
        f'(footprint "{lib}" (layer "F.Cu") (at 10 20 90) (attr {attr})'
        f' (property "Reference" "{ref}") (property "Value" "{value}") {props})'
    )


class ParseTest(unittest.TestCase):
    def test_bare_atoms_keep_their_text(self):
        # KiCad 5 writes values unquoted; 0.10 must not become 0.1, nor t become True.
        text = (
            "(kicad_pcb (version 20171130)"
            " (module R:R_0603 (layer F.Cu) (at 1 2) (attr smd)"
            " (fp_text reference R1) (fp_text value 0.10))"
            " (module R:R_0603 (layer F.Cu) (at 1 2) (attr smd)"
            " (fp_text reference R2) (fp_text value t)))"
        )
        values = {fp.fields["Designator"]: fp.fields["Value"] for fp in parse_pcb_footprints(text)}
        self.assertEqual(values, {"R1": "0.10", "R2": "t"})

    def test_properties_do_not_replace_built_in_fields(self):
        props = '(property "Package" "0603") (property "Rotation" "45") (property "MPN" "X1")'
        (fp,) = parse_pcb_footprints(_board(_fp("R1", "1k", props=props)))
        self.assertEqual(fp.fields["Package"], "R_0603")
        self.assertEqual(fp.fields["Rotation"], "90.0")
        self.assertEqual(fp.fields["MPN"], "X1")

    def test_lcsc_property_is_the_part_number(self):
        (fp,) = parse_pcb_footprints(_board(_fp("R1", "1k", props='(property "LCSC" "C21190")')))
        self.assertEqual(fp.fields["LCSC Part Number"], "C21190")


class ExcludeTest(unittest.TestCase):
    def setUp(self):
        self.footprints = parse_pcb_footprints(
            _board(
                _fp("R1", "1k"),
                _fp("LOGO1", "logo", attr="exclude_from_bom exclude_from_pos_files"),
                _fp("TP1", "tp", attr="smd exclude_from_pos_files"),
                _fp("JP1", "jp", attr="smd exclude_from_bom"),
                _fp("R2", "1k", attr="smd dnp"),
            )
        )

    def _refs(self, fields):
        return [line.split(",")[0] for line in make_bom(self.footprints, fields).splitlines()[1:]]

    def test_bom_leaves_off_parts_excluded_from_it(self):
        self.assertEqual(self._refs(FIELDS_BOM), ["R1", "TP1"])

    def test_cpl_leaves_off_parts_excluded_from_either(self):
        self.assertEqual(self._refs(FIELDS_CPL), ["R1"])

    def test_kicad5_virtual_is_excluded_from_both(self):
        text = (
            "(kicad_pcb (version 20171130)"
            " (module H:Hole (layer F.Cu) (at 1 2) (attr virtual)"
            ' (fp_text reference H1) (fp_text value "hole")))'
        )
        self.assertEqual(make_bom(parse_pcb_footprints(text), FIELDS_BOM).splitlines()[1:], [])


if __name__ == "__main__":
    unittest.main()
