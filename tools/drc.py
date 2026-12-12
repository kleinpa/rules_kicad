"""Run headless KiCad DRC checks via kicad-cli."""

import json
import os
import sys
import tempfile

from absl import app, flags

from tools.kicad_cli_util import check_kicad_cli, stage_board

FLAGS = flags.FLAGS

# The violation severities that fail the check, for each --severity.
SEVERITIES = {
    "error": ("error",),
    "warning": ("error", "warning"),
    "all": ("error", "warning"),
}
flags.DEFINE_string("input", "", "Path to .kicad_pcb file")
flags.DEFINE_string("output", "", "Optional path to write DRC JSON report")
flags.DEFINE_enum(
    "severity",
    "error",
    ["error", "warning", "all"],
    "Lowest DRC severity that fails: error, or warning (errors and warnings; 'all' is the same).",
)
flags.DEFINE_bool(
    "allow_unconnected",
    False,
    "If True, ignore unconnected_items count (useful for unrouted generated PCBs).",
)
flags.DEFINE_list(
    "ignore_types",
    [],
    "Optional DRC violation type names to ignore (e.g. silk_over_copper).",
)
flags.DEFINE_list(
    "project_files",
    [],
    "The board's .kicad_pro and/or .kicad_dru, so DRC checks its design rules and exclusions.",
)
flags.DEFINE_string("kicad_cli", "kicad-cli", "Path or name of kicad-cli binary.")


def run_drc(
    input_path: str,
    output_path: str = "",
    severity: str = "error",
    allow_unconnected: bool = False,
    ignore_types: list[str] | None = None,
    kicad_cli: str = "kicad-cli",
    project_files: list[str] | None = None,
) -> dict:
    ignored = set(ignore_types or [])
    with tempfile.TemporaryDirectory(prefix="kicad_drc_") as tmpdir:
        # Upgraded in the scratch directory so legacy boards check cleanly.
        work_pcb = stage_board(input_path, tmpdir, project_files or [], kicad_cli=kicad_cli)

        report_path = output_path or os.path.join(tmpdir, "drc.json")
        # Each --severity-* flag selects only its own level, and --severity-all also
        # reports violations the project excludes, so name the levels explicitly.
        failing = SEVERITIES[severity]
        sev_flags = [f"--severity-{level}" for level in failing]

        check_kicad_cli(
            [
                "pcb",
                "drc",
                "--format",
                "json",
                "--units",
                "mm",
                *sev_flags,
                "--output",
                report_path,
                work_pcb,
            ],
            kicad_cli=kicad_cli,
        )

        with open(report_path, "r", encoding="utf-8") as f:
            report = json.load(f)

    violations = [
        v
        for v in report.get("violations", [])
        if v.get("type") not in ignored
        and v.get("severity") in failing
    ]
    unconnected = [] if allow_unconnected else report.get("unconnected_items", [])

    if violations or unconnected:
        lines = [
            f"DRC failed for {input_path}: "
            f"{len(violations)} violation(s), {len(unconnected)} unconnected item(s)."
        ]
        for v in violations[:20]:
            lines.append(f"  - [{v.get('severity')}] {v.get('type')}: {v.get('description')}")
        for u in unconnected[:10]:
            lines.append(f"  - [unconnected] {u.get('description')}")
        raise AssertionError("\n".join(lines))

    return report


def main(argv):
    del argv
    if not FLAGS.input:
        raise ValueError("--input is required")
    try:
        run_drc(
            input_path=FLAGS.input,
            output_path=FLAGS.output,
            severity=FLAGS.severity,
            allow_unconnected=FLAGS.allow_unconnected,
            ignore_types=FLAGS.ignore_types,
            kicad_cli=FLAGS.kicad_cli,
            project_files=FLAGS.project_files,
        )
    except AssertionError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    app.run(main)
