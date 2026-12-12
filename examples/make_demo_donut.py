"""Build a demo donut KiCad PCB file via sexpdata (zero pcbnew dependency)."""

import uuid

import sexpdata
from absl import app, flags
from sexpdata import Symbol as S

FLAGS = flags.FLAGS
flags.DEFINE_string("output", "", "Output path.")

NAMESPACE = uuid.UUID("7f3b5a40-9d23-4b88-8c7e-1e2f3a4b5c6d")


def det_uuid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, name))


def kicad_circle(cx: float, cy: float, radius: float, key: str, layer: str = "Edge.Cuts"):
    return [
        S("gr_circle"),
        [S("center"), cx, cy],
        [S("end"), cx + radius, cy],
        [S("stroke"), [S("width"), 0.1], [S("type"), S("default")]],
        [S("fill"), S("none")],
        [S("layer"), layer],
        [S("uuid"), det_uuid(key)],
    ]


def make_donut_pcb_sexpr() -> str:
    board = [
        S("kicad_pcb"),
        [S("version"), 20240108],
        [S("generator"), "rules_kicad_demo"],
        [S("generator_version"), "8.0"],
        [S("general"), [S("thickness"), 1.6], [S("legacy_teardrops"), S("no")]],
        [S("paper"), "A4"],
        [
            S("layers"),
            [0, "F.Cu", S("signal")],
            [31, "B.Cu", S("signal")],
            [34, "B.Paste", S("user")],
            [35, "F.Paste", S("user")],
            [36, "B.SilkS", S("user"), "B.Silkscreen"],
            [37, "F.SilkS", S("user"), "F.Silkscreen"],
            [38, "B.Mask", S("user")],
            [39, "F.Mask", S("user")],
            [44, "Edge.Cuts", S("user")],
            [46, "B.CrtYd", S("user"), "B.Courtyard"],
            [47, "F.CrtYd", S("user"), "F.Courtyard"],
            [48, "B.Fab", S("user")],
            [49, "F.Fab", S("user")],
        ],
        [S("setup"), [S("pad_to_mask_clearance"), 0]],
        [S("net"), 0, ""],
        kicad_circle(100.0, 100.0, 40.0, "outer"),
        kicad_circle(100.0, 100.0, 15.0, "inner"),
    ]
    return sexpdata.dumps(board) + "\n"


def main(argv):
    del argv
    with open(FLAGS.output, "w", encoding="utf-8") as out:
        out.write(make_donut_pcb_sexpr())


if __name__ == "__main__":
    app.run(main)
