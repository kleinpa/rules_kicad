"""Convert a .kicad_pcb file into a Gerber + drill archive via kicad-cli."""

import os
import tempfile
import zipfile
from typing import List

from absl import app, flags

from tools import sexp_util
from tools.kicad_cli_util import check_kicad_cli

FLAGS = flags.FLAGS
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Path to write .zip file containing gerbers")
flags.DEFINE_list(
    "layers",
    [],
    "Optional explicit layer list. If empty, auto-detects copper + standard fab layers.",
)
flags.DEFINE_bool(
    "protel_extensions",
    True,
    "Use Protel Gerber file extensions (.gtl, .gbl, .gko, etc.).",
)
flags.DEFINE_string("kicad_cli", "kicad-cli", "Path or name of kicad-cli binary.")


def detect_plot_layers(pcb_path: str) -> List[str]:
    """The board's copper layers plus the standard fab layers."""
    with open(pcb_path, "r", encoding="utf-8", errors="replace") as f:
        tree = sexp_util.loads(f.read())

    copper_layers: List[str] = []
    for item in tree[1:]:
        if isinstance(item, list) and item and sexp_util.sym_str(item[0]) == "layers":
            for layer_def in item[1:]:
                if isinstance(layer_def, list) and len(layer_def) >= 2:
                    name = sexp_util.sym_str(layer_def[1])
                    if name.endswith(".Cu"):
                        copper_layers.append(name)
            break

    return [
        *(copper_layers or ["F.Cu", "B.Cu"]),
        "F.Paste",
        "B.Paste",
        "F.SilkS",
        "B.SilkS",
        "F.Mask",
        "B.Mask",
        "Edge.Cuts",
    ]


def kicad_file_to_gerber_archive_file(
    input_path: str,
    output_path: str,
    layers: List[str] | None = None,
    protel_extensions: bool = True,
    kicad_cli: str = "kicad-cli",
) -> None:
    plot_layers = layers if layers else detect_plot_layers(input_path)

    with tempfile.TemporaryDirectory(prefix="kicad_gerbers_") as temp_path:
        gerber_args = [
            "pcb",
            "export",
            "gerbers",
            "--output",
            temp_path,
            "--layers",
            ",".join(plot_layers),
            "--subtract-soldermask",
            "--no-x2",
            "--no-netlist",
        ]
        if not protel_extensions:
            gerber_args.append("--no-protel-ext")
        gerber_args.append(input_path)

        check_kicad_cli(gerber_args, kicad_cli=kicad_cli)

        drill_args = [
            "pcb",
            "export",
            "drill",
            "--output",
            temp_path,
            "--format",
            "excellon",
            "--drill-origin",
            "absolute",
            "--excellon-units",
            "mm",
            input_path,
        ]
        check_kicad_cli(drill_args, kicad_cli=kicad_cli)

        collected = []
        for root, _, files in os.walk(temp_path):
            for file in sorted(files):
                if file.endswith(".gbrjob"):
                    continue
                full_path = os.path.join(root, file)
                arcname = file
                if protel_extensions and arcname.endswith(".gm1"):
                    arcname = arcname[:-4] + ".gko"
                collected.append((arcname, full_path))

        collected.sort(key=lambda item: item[0])

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for arcname, full_path in collected:
                with open(full_path, "rb") as src_fp:
                    data = src_fp.read()
                info = zipfile.ZipInfo(filename=arcname, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zf.writestr(info, data)


def main(argv):
    del argv
    if not FLAGS.input or not FLAGS.output:
        raise ValueError("--input and --output are required")
    kicad_file_to_gerber_archive_file(
        input_path=FLAGS.input,
        output_path=FLAGS.output,
        layers=FLAGS.layers,
        protel_extensions=FLAGS.protel_extensions,
        kicad_cli=FLAGS.kicad_cli,
    )


if __name__ == "__main__":
    app.run(main)
