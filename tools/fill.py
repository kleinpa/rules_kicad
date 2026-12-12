"""Fill a board's copper zones headlessly via kicad-cli (DRC with --refill-zones --save-board)."""

import os
import shutil
import sys
import tempfile

from absl import app, flags

from tools.kicad_cli_util import check_kicad_cli, stage_board

FLAGS = flags.FLAGS
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Path to write the filled .kicad_pcb file")
flags.DEFINE_list(
    "project_files",
    [],
    "The board's .kicad_pro and/or .kicad_dru, so the fill follows its design rules.",
)
flags.DEFINE_string("kicad_cli", "kicad-cli", "Path or name of kicad-cli binary.")


def fill_zones(
    input_path: str,
    output_path: str,
    kicad_cli: str = "kicad-cli",
    project_files: list[str] | None = None,
) -> None:
    with tempfile.TemporaryDirectory(prefix="kicad_fill_") as tmpdir:
        work_pcb = stage_board(input_path, tmpdir, project_files or [], kicad_cli=kicad_cli)
        check_kicad_cli(
            [
                "pcb",
                "drc",
                "--refill-zones",
                "--save-board",
                "--format",
                "json",
                "--output",
                os.path.join(tmpdir, "drc.json"),
                work_pcb,
            ],
            kicad_cli=kicad_cli,
        )
        shutil.copyfile(work_pcb, output_path)


def main(argv):
    del argv
    if not FLAGS.input or not FLAGS.output:
        raise ValueError("--input and --output are required")
    fill_zones(FLAGS.input, FLAGS.output, FLAGS.kicad_cli, FLAGS.project_files)


if __name__ == "__main__":
    sys.exit(app.run(main))
