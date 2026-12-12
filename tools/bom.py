"""Extract BOM and CPL (pick-and-place) CSVs from a .kicad_pcb file via sexpdata."""

import csv
import io
import logging
from collections import OrderedDict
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

        # Properties first, so one named like a built-in field (a symbol's
        # "Package", say) cannot replace it.
        fields = {
            **extra_props,
            "Designator": reference,
            "Package": package,
            "Value": value,
            "Mid X": _format_num(x),
            "Mid Y": _format_num(-y),
            "Rotation": _format_num(rot),
            "Layer": layer_to_name(layer),
        }
        footprints.append(Footprint(fields, exclude_from_bom, exclude_from_pos))

    return footprints


def make_bom(
    footprints: List[Footprint],
    field_names: List[str],
    component_info: ComponentInfo | None = None,
) -> str:
    fp = io.StringIO()
    writer = csv.DictWriter(fp, fieldnames=field_names, lineterminator="\n")
    writer.writeheader()

    placement = bool(PLACEMENT_FIELDS & set(field_names))
    for item in footprints:
        # A part excluded from the BOM is left off both outputs; one excluded only
        # from position files is left off a CPL.
        if item.exclude_from_bom or (placement and item.exclude_from_pos):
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
            else:
                logging.warning("missing part information for %s", key)
                continue

        row = OrderedDict()
        for field_name in field_names:
            if field_name in bom_info:
                row[field_name] = bom_info[field_name]
            else:
                raise ValueError(
                    f"unknown field '{field_name}' must be one of {list(bom_info.keys())}"
                )
        writer.writerow(row)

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
