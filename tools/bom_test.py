"""Tests for BOM/CPL extraction."""

import csv
import io
import unittest

from tools.bom import make_bom, parse_pcb_footprints

FIELDS_BOM = ["Designator", "Package", "Value"]
FIELDS_CPL = ["Designator", "Mid X", "Mid Y", "Rotation", "Layer"]


def _board(*footprints: str) -> str:
    return "(kicad_pcb (version 20240108)\n" + "\n".join(footprints) + "\n)"


def _fp(
    ref: str,
    value: str,
    attr: str = "smd",
    props: str = "",
    lib: str = "R:R_0603",
    layer: str = "F.Cu",
    angle: float = 90,
) -> str:
    return (
        f'(footprint "{lib}" (layer "{layer}") (at 10 20 {angle}) (attr {attr})'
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

    def test_rotation_offset_property_turns_the_part(self):
        props = '(property "JLCPCB Rotation Offset" "270")'
        (fp,) = parse_pcb_footprints(_board(_fp("U1", "chip", props=props)))
        self.assertEqual(fp.fields["Rotation"], "0.0")


class PlacementTest(unittest.TestCase):
    def _place(self, **kwargs):
        (fp,) = parse_pcb_footprints(_board(_fp("U1", "chip", **kwargs)))
        return tuple(float(fp.fields[f]) for f in ("Mid X", "Mid Y", "Rotation"))

    def test_bottom_rotation_is_seen_from_the_bottom(self):
        rotations = {a: self._place(layer="B.Cu", angle=a)[2] for a in (0, 90, 180, -90, -67.5)}
        self.assertEqual(rotations, {0: 180, 90: 90, 180: 0, -90: 270, -67.5: 247.5})

    def test_rotation_offset_is_the_same_on_either_side(self):
        props = '(property "JLCPCB Rotation Offset" "90")'
        self.assertEqual(self._place(props=props, angle=30)[2], 120)
        self.assertEqual(self._place(props=props, angle=30, layer="B.Cu")[2], 240)

    def test_position_offset_turns_with_the_part(self):
        props = '(property "JLCPCB Position Offset" "1,5")'
        self.assertEqual(self._place(props=props, angle=0), (11, -15, 0))
        self.assertEqual(self._place(props=props, angle=90), (5, -19, 90))
        # Flipped top to bottom, then turned.
        self.assertEqual(self._place(props=props, angle=0, layer="B.Cu"), (11, -25, 180))
        self.assertEqual(self._place(props=props, angle=90, layer="B.Cu"), (15, -19, 90))

    def test_bad_offset_names_the_part(self):
        with self.assertRaisesRegex(ValueError, r"^U1 \(R_0603 chip\): .*'x,y' in mm"):
            self._place(props='(property "JLCPCB Position Offset" "5")')


class GroupTest(unittest.TestCase):
    def setUp(self):
        self.footprints = parse_pcb_footprints(
            _board(_fp("R10", "1k"), _fp("R3", "2k"), _fp("R2", "1k"))
        )

    def test_bom_lists_identical_parts_on_one_row(self):
        self.assertEqual(
            make_bom(self.footprints, ["Comment", "Designator", "Footprint"]).splitlines(),
            ["Comment,Designator,Footprint", '1k,"R2,R10",R_0603', "2k,R3,R_0603"],
        )

    def test_cpl_has_a_row_per_part(self):
        rows = make_bom(self.footprints, FIELDS_CPL).splitlines()[1:]
        self.assertEqual([row.split(",")[0] for row in rows], ["R10", "R3", "R2"])


class FieldTest(unittest.TestCase):
    def test_part_missing_a_field_names_the_part(self):
        footprints = parse_pcb_footprints(
            _board(_fp("R1", "1k", props='(property "LCSC" "C21190")'), _fp("R2", "2k"))
        )
        with self.assertRaisesRegex(ValueError, r"^R2 \(R_0603 2k\) has no 'LCSC Part Number'"):
            make_bom(footprints, FIELDS_BOM + ["LCSC Part Number"])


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
        rows = csv.DictReader(io.StringIO(make_bom(self.footprints, fields)))
        return [ref for row in rows for ref in row["Designator"].split(",")]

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
