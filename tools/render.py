"""Render a 3D raytraced image of a .kicad_pcb file via kicad-cli."""

from absl import app, flags

from tools.kicad_cli_util import check_kicad_cli

FLAGS = flags.FLAGS
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Path to write .png or .jpg file")
flags.DEFINE_string("side", "top", "View side: top, bottom, left, right, front, back")
flags.DEFINE_integer("width", 1600, "Image width in pixels")
flags.DEFINE_integer("height", 900, "Image height in pixels")
flags.DEFINE_string("quality", "high", "Render quality: basic, high")
flags.DEFINE_string("background", "transparent", "Background: default, transparent, opaque")
flags.DEFINE_string("rotate", "", "Optional 3D rotation angles 'X,Y,Z'")
flags.DEFINE_string("kicad_cli", "kicad-cli", "Path or name of kicad-cli binary.")


def render_pcb(
    input_path: str,
    output_path: str,
    side: str = "top",
    width: int = 1600,
    height: int = 900,
    quality: str = "high",
    background: str = "transparent",
    rotate: str = "",
    kicad_cli: str = "kicad-cli",
) -> None:
    args = [
        "pcb",
        "render",
        "--output",
        output_path,
        "--side",
        side,
        "--width",
        str(width),
        "--height",
        str(height),
        "--quality",
        quality,
    ]
    if background:
        args.extend(["--background", background])
    if rotate:
        args.extend(["--rotate", rotate])
    args.append(input_path)

    check_kicad_cli(args, kicad_cli=kicad_cli)


def main(argv):
    del argv
    if not FLAGS.input or not FLAGS.output:
        raise ValueError("--input and --output are required")
    render_pcb(
        input_path=FLAGS.input,
        output_path=FLAGS.output,
        side=FLAGS.side,
        width=FLAGS.width,
        height=FLAGS.height,
        quality=FLAGS.quality,
        background=FLAGS.background,
        rotate=FLAGS.rotate,
        kicad_cli=FLAGS.kicad_cli,
    )


if __name__ == "__main__":
    app.run(main)
