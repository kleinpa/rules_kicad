# rules_kicad

Bazel rules wrapping headless `kicad-cli` (KiCad 9 or newer; tested on 10) and pure-Python `sexpdata` S-expression parsing for reproducible PCB fabrication, DRC verification, 3D STEP export, and raytraced rendering.

These rules use a hermetic Python toolchain (`rules_python`) and expect `kicad-cli` to be installed on `PATH` (with zero `pcbnew` SWIG C++ Python binding coupling).

## Usage

In `MODULE.bazel`:

```starlark
bazel_dep(name = "rules_kicad")
git_override(
    module_name = "rules_kicad",
    remote = "https://github.com/kleinpa/rules_kicad",
    commit = "...",
)
```

### Rules (`@rules_kicad//tools:defs.bzl`)

* **`kicad_gerbers(name, src, layers=[], protel_extensions=True)`**: Exports copper, mask, paste, silkscreen, and `Edge.Cuts` Gerbers plus Excellon drill files via `kicad-cli` into a `.zip` archive ready for JLCPCB. The archive's metadata is fixed, but KiCad writes the plot date into each file, so the bytes differ between builds.
* **`kicad_bom(name, src, component_file=None, fields=[...])`**: Parses footprints via `sexpdata` to emit BOM or CPL (centroid pick-and-place) `.csv` files. Fields come from the footprint: its designator, package, value, placement and properties (an `LCSC` property is also the `LCSC Part Number`). A BOM lists identical parts on one row. `Comment`, `Designator`, `Footprint` and `LCSC Part #` give the BOM headers JLCPCB expects. CPL rotations are as seen from the part's own side of the board, as JLCPCB reads them; where its library draws a part differently from the footprint, a `JLCPCB Rotation Offset` property (degrees counter-clockwise) and a `JLCPCB Position Offset` property (`x,y` in mm, y up, in the footprint's library frame) correct the placement. A part without a requested field fails the build. Footprints marked DNP or excluded from the BOM are left off both; those excluded from position files are left off a CPL (any output asking for `Mid X`, `Mid Y`, `Rotation` or `Layer`). For boards whose footprints lack these properties, a `component_file` CSV keyed by `(Package, Value)` can supply the fields and rotation offsets instead; parts it does not list are left off.
* **`kicad_fill_zones(name, src, project_files=[])`**: The board with its copper zones filled, as `<name>.kicad_pcb` (so `name` must differ from the source file's stem).
* **`kicad_drc_test(name, src, severity="error", allow_unconnected=False, ignore_types=[], project_files=[])`**: Runs `kicad-cli pcb drc --format json` as a Bazel test target. `severity = "error"` fails on errors only; `"warning"` (or `"all"`) fails on errors and warnings. Violations the project excludes never fail it.
* **`kicad_step(name, src, board_only=False, subst_models=True)`**: Exports a 3D `.step` mechanical model via `kicad-cli pcb export step`.
* **`kicad_render(name, src, side="top", width=1600, height=900, quality="high", rotate="")`**: Renders a raytraced 3D `.png` preview via `kicad-cli pcb render`.

`kicad_fill_zones` and `kicad_drc_test` work on a copy of the board, so by default they see only the design rules stored in the board itself. Pass the board's `.kicad_pro` (net classes, clearances, DRC severities and exclusions) and `.kicad_dru` (custom rules) as `project_files` to apply the project's rules.
