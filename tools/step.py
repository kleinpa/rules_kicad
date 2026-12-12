"""Export a 3D STEP model from a .kicad_pcb file via kicad-cli."""

from absl import app, flags

from tools.kicad_cli_util import check_kicad_cli

FLAGS = flags.FLAGS
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Path to write .step file")
flags.DEFINE_bool("board_only", False, "Exclude 3D component models")
flags.DEFINE_bool("subst_models", True, "Substitute STEP/IGS models in place of VRML")
flags.DEFINE_string("kicad_cli", "kicad-cli", "Path or name of kicad-cli binary.")


def export_step(
    input_path: str,
    output_path: str,
    board_only: bool = False,
    subst_models: bool = True,
    kicad_cli: str = "kicad-cli",
) -> None:
    args = ["pcb", "export", "step", "--force", "--no-dnp", "--output", output_path]
    if board_only:
        args.append("--board-only")
    if subst_models:
        args.append("--subst-models")
    args.append(input_path)

    check_kicad_cli(args, kicad_cli=kicad_cli)


def main(argv):
    del argv
    if not FLAGS.input or not FLAGS.output:
        raise ValueError("--input and --output are required")
    export_step(
        input_path=FLAGS.input,
        output_path=FLAGS.output,
        board_only=FLAGS.board_only,
        subst_models=FLAGS.subst_models,
        kicad_cli=FLAGS.kicad_cli,
    )


if __name__ == "__main__":
    app.run(main)
