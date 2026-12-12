"""Tests for the DRC and zone-fill wrappers, against a stand-in kicad-cli."""

import json
import os
import stat
import tempfile
import textwrap
import unittest

from tools.drc import run_drc
from tools.kicad_cli_util import stage_board

# Records its arguments and the files beside the board, then answers like
# kicad-cli: `pcb upgrade` exits with $FAKE_UPGRADE_EXIT, `pcb drc` writes the
# violations in $FAKE_VIOLATIONS that match the --severity-* flags it was given.
FAKE_CLI = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    board = args[-1]
    with open(os.environ["FAKE_LOG"], "a") as log:
        log.write(json.dumps({"args": args, "files": sorted(os.listdir(os.path.dirname(board)))}) + "\\n")
    if args[:2] == ["pcb", "upgrade"]:
        sys.exit(int(os.environ.get("FAKE_UPGRADE_EXIT", "0")))
    levels = {a[len("--severity-"):] for a in args if a.startswith("--severity-")}
    if "all" in levels:
        levels = {"error", "warning", "exclusion"}
    report = [v for v in json.loads(os.environ["FAKE_VIOLATIONS"]) if v["severity"] in levels]
    with open(args[args.index("--output") + 1], "w") as out:
        json.dump({"violations": report, "unconnected_items": []}, out)
    """
)


class FakeCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.cli = os.path.join(d, "kicad-cli")
        with open(self.cli, "w") as f:
            f.write(FAKE_CLI)
        os.chmod(self.cli, os.stat(self.cli).st_mode | stat.S_IEXEC)
        self.board = os.path.join(d, "my.kicad_pcb")
        self.pro = os.path.join(d, "my.kicad_pro")
        self.dru = os.path.join(d, "my.kicad_dru")
        for path in (self.board, self.pro, self.dru):
            with open(path, "w") as f:
                f.write("x")
        self.log = os.path.join(d, "log")
        self._env = {"FAKE_LOG": self.log, "FAKE_UPGRADE_EXIT": "0", "FAKE_VIOLATIONS": "[]"}
        for k, v in self._env.items():
            self.addCleanup(os.environ.pop, k, None)
            os.environ[k] = v

    def _violations(self, *severities):
        os.environ["FAKE_VIOLATIONS"] = json.dumps(
            [{"type": f"t_{s}", "severity": s, "description": s} for s in severities]
        )

    def _calls(self):
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def test_warning_severity_still_fails_on_errors(self):
        self._violations("error")
        with self.assertRaises(AssertionError):
            run_drc(self.board, severity="warning", kicad_cli=self.cli)

    def test_warning_severity_fails_on_warnings(self):
        self._violations("warning")
        with self.assertRaises(AssertionError):
            run_drc(self.board, severity="warning", kicad_cli=self.cli)

    def test_error_severity_passes_warnings(self):
        self._violations("warning")
        run_drc(self.board, severity="error", kicad_cli=self.cli)

    def test_all_severity_ignores_excluded_violations(self):
        self._violations("exclusion")
        run_drc(self.board, severity="all", kicad_cli=self.cli)

    def test_project_files_sit_beside_the_board(self):
        run_drc(self.board, project_files=[self.pro, self.dru], kicad_cli=self.cli)
        drc_call = self._calls()[-1]
        self.assertEqual(drc_call["args"][:2], ["pcb", "drc"])
        self.assertIn("board.kicad_pro", drc_call["files"])
        self.assertIn("board.kicad_dru", drc_call["files"])

    def test_failed_upgrade_is_an_error(self):
        os.environ["FAKE_UPGRADE_EXIT"] = "1"
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(RuntimeError, "pcb upgrade failed"):
                stage_board(self.board, work, kicad_cli=self.cli)

    def test_other_project_files_are_refused(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaises(ValueError):
                stage_board(self.board, work, [self.board], kicad_cli=self.cli)


if __name__ == "__main__":
    unittest.main()
