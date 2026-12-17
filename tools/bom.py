"""Extract BOM and CPL (pick-and-place) CSVs from a .kicad_pcb file via sexpdata."""

import csv
import io
import logging
import math
import re
from dataclasses import dataclass
from typing import Dict, List, TextIO, Tuple

from absl import app, flags

from tools import sexp_util

FLAGS = flags.FLAGS
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Path to write .csv file")
flags.DEFINE_string(
    "component_file",
    "",
    "Path to .csv file containing extra information about parts to include on BOM",
)
flags.DEFINE_list("fields", ["Designator", "Package", "Value"], "")

KEY_FIELDS = ["Package", "Value"]

# Fields that place a part; asking for any of them makes the output a CPL.
PLACEMENT_FIELDS = {"Mid X", "Mid Y", "Rotation", "Layer"}

# Footprint properties for parts drawn differently in the assembler's library: degrees
# counter-clockwise to add to the part's rotation, and "x,y" in mm from the footprint's
# origin to the assembler's. Both are in the footprint's own frame as drawn in its library,
# seen from the part's side with y up, so they hold on either side of the board.
ROTATION_OFFSET_PROPERTY = "JLCPCB Rotation Offset"
POSITION_OFFSET_PROPERTY = "JLCPCB Position Offset"

ComponentInfo = Dict[Tuple[str, ...], Dict[str, str]]


@dataclass
class Footprint:
    """A placed footprint: its BOM/CPL fields and which outputs leave it off."""

    fields: Dict[str, str]
    exclude_from_bom: bool = False
    exclude_from_pos: bool = False


def _format_num(val: float) -> str:
    # Match clean float formatting while avoiding '-0.0'
    val = round(float(val), 6)
    if val == 0:
        val = 0.0
    text = f"{val}"
    return text


def layer_to_name(layer: str) -> str:
    if layer == "F.Cu":
        return "top"
    if layer == "B.Cu":
        return "bottom"
    raise ValueError(f"unknown name for layer: {layer}")


def placement(
    x: float, y: float, angle: float, layer: str, props: Dict[str, str]
) -> Tuple[float, float, float]:
    """The CPL's x, y (up) and rotation for a footprint at KiCad's x, y (down) and angle.

    KiCad turns every footprint as seen from the front; assemblers turn a part as seen from
    its own side, and flipping one in KiCad mirrors it top to bottom. So a bottom part's
    rotation is 180 degrees less KiCad's angle.
    """
    bottom = layer == "B.Cu"
    try:
        turn = float(props.get(ROTATION_OFFSET_PROPERTY, "").strip() or 0)
        dx, dy = map(float, (props.get(POSITION_OFFSET_PROPERTY, "").strip() or "0,0").split(","))
    except ValueError as e:
        raise ValueError(
            f"{ROTATION_OFFSET_PROPERTY!r} takes degrees and {POSITION_OFFSET_PROPERTY!r} "
            f"takes 'x,y' in mm: {e}"
        ) from e
    if bottom:
        dy = -dy
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    rotation = (180.0 - angle if bottom else angle) + turn
    return x + dx * cos - dy * sin, -y + dx * sin + dy * cos, rotation % 360.0


def read_component_file(f: TextIO, key_fields: List[str] = KEY_FIELDS) -> ComponentInfo:
    """Read a CSV file and split fields into a composite key and remaining data."""
    components: ComponentInfo = {}
    reader = csv.DictReader(f)
    if reader.fieldnames is None:
        raise ValueError("component CSV file has no header row")
    for field in key_fields:
        if field not in reader.fieldnames:
            raise ValueError(f"component file does not contain required field {field}")
    for row in reader:
        cleaned = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        key = tuple(cleaned.pop(field) for field in key_fields)
        components[key] = cleaned
    return components


def parse_pcb_footprints(pcb_text: str) -> List[Footprint]:
    """Parse footprints from KiCad 5 (module ...) or KiCad 6-10 (footprint ...) S-expressions."""
    tree = sexp_util.loads(pcb_text)
    footprints: List[Footprint] = []

    for node in tree[1:]:
        if not (isinstance(node, list) and len(node) >= 2):
            continue
        head = sexp_util.sym_str(node[0])
        if head not in ("footprint", "module"):
            continue

        fp_id = sexp_util.sym_str(node[1])
        package = fp_id.split(":", 1)[1] if ":" in fp_id else fp_id

        layer = "F.Cu"
        x = 0.0
        y = 0.0
        rot = 0.0
        reference = ""
        value = ""
        extra_props: Dict[str, str] = {}
        dnp = False
        exclude_from_bom = False
        exclude_from_pos = False

        for child in node[2:]:
            if not (isinstance(child, list) and child):
                continue
            tag = sexp_util.sym_str(child[0])
            if tag == "layer" and len(child) >= 2:
                layer = sexp_util.sym_str(child[1])
            elif tag == "at" and len(child) >= 3:
                x = float(sexp_util.sym_str(child[1]))
                y = float(sexp_util.sym_str(child[2]))
                if len(child) >= 4:
                    try:
                        rot = float(sexp_util.sym_str(child[3]))
                    except ValueError:
                        rot = 0.0
            elif tag == "property" and len(child) >= 3:
                prop_name = sexp_util.sym_str(child[1])
                prop_val = sexp_util.sym_str(child[2])
                if prop_name == "Reference":
                    reference = prop_val
                elif prop_name == "Value":
                    value = prop_val
                else:
                    extra_props[prop_name] = prop_val
                    if prop_name.lower() in ("lcsc", "lcsc part", "lcsc part number"):
                        extra_props["LCSC Part Number"] = prop_val
                        extra_props["LCSC Part #"] = prop_val
            elif tag == "fp_text" and len(child) >= 3:
                kind = sexp_util.sym_str(child[1])
                text_val = sexp_util.sym_str(child[2])
                if kind == "reference" and not reference:
                    reference = text_val
                elif kind == "value" and not value:
                    value = text_val
            elif tag == "attr":
                attrs = {sexp_util.sym_str(a) for a in child[1:] if not isinstance(a, list)}
                if "dnp" in attrs:
                    dnp = True
                # KiCad 5 marked parts left off both the BOM and placement as virtual.
                if attrs & {"exclude_from_bom", "virtual"}:
                    exclude_from_bom = True
                if attrs & {"exclude_from_pos_files", "virtual"}:
                    exclude_from_pos = True

        if dnp:
            continue

        try:
            mid_x, mid_y, rotation = placement(x, y, rot, layer, extra_props)
        except ValueError as e:
            raise ValueError(f"{reference} ({package} {value}): {e}") from e

        # Properties first, so one named like a built-in field (a symbol's
        # "Package", say) cannot replace it.
        fields = {
            **extra_props,
            "Designator": reference,
            "Package": package,
            "Value": value,
            # JLCPCB's names for the same.
            "Footprint": package,
            "Comment": value,
            "Mid X": _format_num(mid_x),
            "Mid Y": _format_num(mid_y),
            "Rotation": _format_num(rotation),
            "Layer": layer_to_name(layer),
        }
        footprints.append(Footprint(fields, exclude_from_bom, exclude_from_pos))

    return footprints


def _natural_key(designator: str) -> List[Tuple[int, str]]:
    """Sorts R2 before R10."""
    return [(int(n), "") if n else (-1, t) for n, t in re.findall(r"(\d+)|(\D+)", designator)]


def _group_rows(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Merge the rows of identical parts into one listing all their designators."""
    groups: Dict[Tuple[str, ...], List[str]] = {}
    first: Dict[Tuple[str, ...], Dict[str, str]] = {}
    for row in rows:
        key = tuple(v for f, v in row.items() if f != "Designator")
        groups.setdefault(key, []).append(row["Designator"])
        first.setdefault(key, row)
    return [
        {**first[key], "Designator": ",".join(sorted(designators, key=_natural_key))}
        for key, designators in groups.items()
    ]


def make_bom(
    footprints: List[Footprint],
    field_names: List[str],
    component_info: ComponentInfo | None = None,
) -> str:
    """The CSV of the given fields: one row per part for a CPL, per group of identical parts
    for a BOM."""
    is_cpl = bool(PLACEMENT_FIELDS & set(field_names))
    rows: List[Dict[str, str]] = []
    for item in footprints:
        # A part excluded from the BOM is left off both outputs; one excluded only
        # from position files is left off a CPL.
        if item.exclude_from_bom or (is_cpl and item.exclude_from_pos):
            continue
        bom_info = dict(item.fields)
        key = tuple(bom_info[f] for f in KEY_FIELDS)

        if component_info:
            if key in component_info:
                comp_data = dict(component_info[key])
                for offset_field in ["Rotation"]:
                    offset_val = float(comp_data.pop(offset_field, 0) or 0)
                    new_rot = (float(bom_info[offset_field]) + offset_val) % 360.0
                    bom_info[offset_field] = _format_num(new_rot)
                bom_info.update(comp_data)
                if "LCSC Part Number" in comp_data:
                    bom_info["LCSC Part #"] = comp_data["LCSC Part Number"]
            else:
                logging.warning("missing part information for %s", key)
                continue

        missing = [f for f in field_names if f not in bom_info]
        if missing:
            raise ValueError(
                f"{bom_info['Designator']} ({bom_info['Package']} {bom_info['Value']}) has no "
                f"{', '.join(repr(f) for f in missing)}: add the footprint property, or mark "
                f"the footprint excluded from the BOM; it has {sorted(bom_info)}"
            )
        rows.append({f: bom_info[f] for f in field_names})

    if not is_cpl and "Designator" in field_names:
        rows = _group_rows(rows)

    fp = io.StringIO()
    writer = csv.DictWriter(fp, fieldnames=field_names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return fp.getvalue()


def main(argv):
    del argv

    with open(FLAGS.input, "r", encoding="utf-8", errors="replace") as f:
        footprints = parse_pcb_footprints(f.read())

    component_info: ComponentInfo = {}
    if FLAGS.component_file:
        with open(FLAGS.component_file, "r", encoding="utf-8") as cf:
            component_info = read_component_file(cf)

    csv_text = make_bom(
        footprints,
        field_names=FLAGS.fields,
        component_info=component_info,
    )
    with open(FLAGS.output, "w", encoding="utf-8") as out:
        out.write(csv_text)


if __name__ == "__main__":
    app.run(main)
