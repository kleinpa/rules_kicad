"""Helpers for invoking kicad-cli in a hermetic/sandbox-safe environment."""

import os
import shutil
import subprocess
import tempfile
from typing import Sequence


def run_kicad_cli(args: Sequence[str], kicad_cli: str = "kicad-cli") -> subprocess.CompletedProcess:
    """Invoke kicad-cli with a writable temporary HOME/XDG directory."""
    with tempfile.TemporaryDirectory(prefix="kicad_cli_home_") as tmp_home:
        env = dict(os.environ)
        env["HOME"] = tmp_home
        env["XDG_CONFIG_HOME"] = os.path.join(tmp_home, ".config")
        env["XDG_DATA_HOME"] = os.path.join(tmp_home, ".local", "share")
        env["XDG_CACHE_HOME"] = os.path.join(tmp_home, ".cache")
        os.makedirs(env["XDG_CONFIG_HOME"], exist_ok=True)
        os.makedirs(env["XDG_DATA_HOME"], exist_ok=True)
        os.makedirs(env["XDG_CACHE_HOME"], exist_ok=True)

        cmd = [kicad_cli, *args]
        return subprocess.run(
            cmd,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )


def check_kicad_cli(
    args: Sequence[str], kicad_cli: str = "kicad-cli", hint: str = ""
) -> subprocess.CompletedProcess:
    """Like run_kicad_cli, but raises RuntimeError, with its output, if kicad-cli fails."""
    res = run_kicad_cli(args, kicad_cli=kicad_cli)
    if res.returncode != 0:
        # Name the command by its leading subcommand words ("pcb export gerbers").
        command = []
        for arg in args:
            if arg.startswith("-") or os.sep in arg or "." in arg:
                break
            command.append(arg)
        raise RuntimeError(
            f"kicad-cli {' '.join(command)} failed (exit {res.returncode}){hint}:\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


PROJECT_EXTENSIONS = (".kicad_pro", ".kicad_dru")


def stage_board(
    input_path: str,
    workdir: str,
    project_files: Sequence[str] = (),
    kicad_cli: str = "kicad-cli",
) -> str:
    """Copy a board into `workdir`, upgraded to the current format, and return its path.

    The board is staged as board.kicad_pcb, and each project file (.kicad_pro for
    net classes, clearances and DRC severities/exclusions; .kicad_dru for custom
    rules) under the same stem, which is how kicad-cli finds them. Without them,
    kicad-cli uses only the rules stored in the board itself.
    """
    work_pcb = os.path.join(workdir, "board.kicad_pcb")
    shutil.copyfile(input_path, work_pcb)
    seen = set()
    for path in project_files:
        ext = os.path.splitext(path)[1]
        if ext not in PROJECT_EXTENSIONS:
            raise ValueError(f"project file must be one of {PROJECT_EXTENSIONS}: {path}")
        if ext in seen:
            raise ValueError(f"more than one {ext} project file given")
        seen.add(ext)
        shutil.copyfile(path, os.path.join(workdir, "board" + ext))
    # Exits 0 both when it upgrades the board and when it is already current.
    check_kicad_cli(
        ["pcb", "upgrade", work_pcb],
        kicad_cli=kicad_cli,
        hint="; rules_kicad needs KiCad 9 or newer",
    )
    return work_pcb
