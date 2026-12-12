"""Bazel rules wrapping headless kicad-cli and sexpdata PCB processing."""

def _kicad_gerbers(ctx):
    output_file = ctx.actions.declare_file("{}.zip".format(ctx.label.name))
    args = [
        "--input={}".format(ctx.file.src.path),
        "--output={}".format(output_file.path),
        "--protel_extensions={}".format("true" if ctx.attr.protel_extensions else "false"),
    ]
    if ctx.attr.layers:
        args.append("--layers={}".format(",".join(ctx.attr.layers)))

    ctx.actions.run(
        inputs = [ctx.file.src],
        outputs = [output_file],
        arguments = args,
        executable = ctx.executable._gerbers_tool,
        use_default_shell_env = True,
        mnemonic = "KicadGerbers",
    )
    return DefaultInfo(files = depset([output_file]))

kicad_gerbers = rule(
    implementation = _kicad_gerbers,
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "layers": attr.string_list(
            default = [],
        ),
        "protel_extensions": attr.bool(
            default = True,
        ),
        "_gerbers_tool": attr.label(
            default = Label("//tools:gerbers"),
            executable = True,
            cfg = "exec",
        ),
    },
)

def _kicad_bom(ctx):
    bom_output = ctx.actions.declare_file("{}.csv".format(ctx.label.name))
    inputs = [ctx.file.src]
    args = [
        "--input={}".format(ctx.file.src.path),
        "--output={}".format(bom_output.path),
        "--fields={}".format(",".join(ctx.attr.fields)),
    ]
    if ctx.file.component_file:
        inputs.append(ctx.file.component_file)
        args.append("--component_file={}".format(ctx.file.component_file.path))

    ctx.actions.run(
        inputs = inputs,
        outputs = [bom_output],
        arguments = args,
        executable = ctx.executable._bom_tool,
        mnemonic = "KicadBom",
    )
    return DefaultInfo(files = depset([bom_output]))

kicad_bom = rule(
    implementation = _kicad_bom,
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "component_file": attr.label(
            allow_single_file = [".csv"],
        ),
        "fields": attr.string_list(
            default = ["Designator", "Package", "Value"],
        ),
        "_bom_tool": attr.label(
            default = Label("//tools:bom"),
            executable = True,
            cfg = "exec",
        ),
    },
)

def _kicad_step(ctx):
    step_output = ctx.actions.declare_file("{}.step".format(ctx.label.name))
    args = [
        "--input={}".format(ctx.file.src.path),
        "--output={}".format(step_output.path),
        "--board_only={}".format("true" if ctx.attr.board_only else "false"),
        "--subst_models={}".format("true" if ctx.attr.subst_models else "false"),
    ]
    ctx.actions.run(
        inputs = [ctx.file.src],
        outputs = [step_output],
        arguments = args,
        executable = ctx.executable._step_tool,
        use_default_shell_env = True,
        mnemonic = "KicadStep",
    )
    return DefaultInfo(files = depset([step_output]))

kicad_step = rule(
    implementation = _kicad_step,
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "board_only": attr.bool(
            default = False,
        ),
        "subst_models": attr.bool(
            default = True,
        ),
        "_step_tool": attr.label(
            default = Label("//tools:step"),
            executable = True,
            cfg = "exec",
        ),
    },
)

def _kicad_render(ctx):
    render_output = ctx.actions.declare_file("{}.png".format(ctx.label.name))
    args = [
        "--input={}".format(ctx.file.src.path),
        "--output={}".format(render_output.path),
        "--side={}".format(ctx.attr.side),
        "--width={}".format(ctx.attr.width),
        "--height={}".format(ctx.attr.height),
        "--quality={}".format(ctx.attr.quality),
        "--background={}".format(ctx.attr.background),
    ]
    if ctx.attr.rotate:
        args.append("--rotate={}".format(ctx.attr.rotate))
    ctx.actions.run(
        inputs = [ctx.file.src],
        outputs = [render_output],
        arguments = args,
        executable = ctx.executable._render_tool,
        use_default_shell_env = True,
        mnemonic = "KicadRender",
    )
    return DefaultInfo(files = depset([render_output]))

kicad_render = rule(
    implementation = _kicad_render,
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "side": attr.string(
            default = "top",
        ),
        "width": attr.int(
            default = 1600,
        ),
        "height": attr.int(
            default = 900,
        ),
        "quality": attr.string(
            default = "high",
        ),
        "background": attr.string(
            default = "transparent",
        ),
        "rotate": attr.string(
            default = "",
        ),
        "_render_tool": attr.label(
            default = Label("//tools:render"),
            executable = True,
            cfg = "exec",
        ),
    },
)

def _kicad_fill_zones(ctx):
    output_file = ctx.actions.declare_file("{}.kicad_pcb".format(ctx.label.name))
    arguments = [
        "--input={}".format(ctx.file.src.path),
        "--output={}".format(output_file.path),
    ]
    if ctx.files.project_files:
        arguments.append("--project_files={}".format(",".join([f.path for f in ctx.files.project_files])))
    ctx.actions.run(
        inputs = [ctx.file.src] + ctx.files.project_files,
        outputs = [output_file],
        executable = ctx.executable._fill_tool,
        arguments = arguments,
        use_default_shell_env = True,
        mnemonic = "KicadFillZones",
        progress_message = "Filling zones of %{input}",
    )
    return [DefaultInfo(files = depset([output_file]))]

kicad_fill_zones = rule(
    implementation = _kicad_fill_zones,
    doc = "The board `src` with its copper zones filled, as `<name>.kicad_pcb`.",
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "project_files": attr.label_list(
            allow_files = [".kicad_pro", ".kicad_dru"],
            doc = "The board's .kicad_pro and/or .kicad_dru. Without them only the rules stored in the board apply.",
        ),
        "_fill_tool": attr.label(
            default = Label("//tools:fill"),
            executable = True,
            cfg = "exec",
        ),
    },
)

def _kicad_drc_test(ctx):
    runner = ctx.actions.declare_file("{}_drc_runner.sh".format(ctx.label.name))
    flags = [
        "--input=\"{}\"".format(ctx.file.src.short_path),
        "--severity={}".format(ctx.attr.severity),
        "--allow_unconnected={}".format("true" if ctx.attr.allow_unconnected else "false"),
    ]
    if ctx.attr.ignore_types:
        flags.append("--ignore_types={}".format(",".join(ctx.attr.ignore_types)))
    if ctx.files.project_files:
        flags.append("--project_files=\"{}\"".format(",".join([f.short_path for f in ctx.files.project_files])))

    script = "#!/usr/bin/env bash\nset -euo pipefail\nexec \"{}\" {}\n".format(
        ctx.executable._drc_tool.short_path,
        " ".join(flags),
    )
    ctx.actions.write(
        output = runner,
        content = script,
        is_executable = True,
    )
    runfiles = ctx.runfiles(files = [ctx.file.src] + ctx.files.project_files).merge(
        ctx.attr._drc_tool[DefaultInfo].default_runfiles,
    )
    return DefaultInfo(
        executable = runner,
        runfiles = runfiles,
    )

kicad_drc_test = rule(
    implementation = _kicad_drc_test,
    test = True,
    attrs = {
        "src": attr.label(
            allow_single_file = [".kicad_pcb"],
            mandatory = True,
        ),
        "project_files": attr.label_list(
            allow_files = [".kicad_pro", ".kicad_dru"],
            doc = "The board's .kicad_pro and/or .kicad_dru. Without them only the rules stored in the board apply.",
        ),
        "severity": attr.string(
            default = "error",
            values = ["error", "warning", "all"],
            doc = "Lowest severity that fails: error, or warning (errors and warnings; all is the same).",
        ),
        "allow_unconnected": attr.bool(
            default = False,
        ),
        "ignore_types": attr.string_list(
            default = [],
        ),
        "_drc_tool": attr.label(
            default = Label("//tools:drc"),
            executable = True,
            cfg = "target",
        ),
    },
)
