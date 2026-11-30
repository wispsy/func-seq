"""Explicit trusted resolver selection and optional Expose Interface presentation."""

import contextlib
from pathlib import Path
import sys

from expose_interface import Interface, UsageError, option
from .expressions import MAX_BYTES, canonical
from .operations import NativeResolver, Resolver, schema_json as _schema_json
from .cli import _module_path
from importlib import import_module
import re

from .application import execute
from .workflow import decode_json, load


def selected_resolver(target, names, version):
    """Import only the resolver object explicitly chosen by the trusted host."""
    module, separator, attribute = target.partition(":")
    if not separator or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", module) or not attribute.isidentifier():
        raise ValueError("Resolver must be a trusted module:attribute")
    with _module_path():
        resolver = getattr(import_module(module), attribute)
    if not isinstance(resolver, Resolver):
        raise TypeError("The selected attribute must implement operation resolution")
    return NativeResolver({name: resolver.resolve(name) for name in dict.fromkeys(names)}, version=version)


def _inputs(path):
    with Path(path).open("rb") as stream:
        value = decode_json(stream.read(MAX_BYTES + 1), source=path)
    if type(value) is not dict or set(value) != {"schema", "inputs"} or type(value["schema"]) is not int or value["schema"] != 1 or type(value["inputs"]) is not dict:
        raise ValueError("Inputs require {schema: 1, inputs: {...}}")
    return value["inputs"]


def _selection(function):
    function = option("--resolver", required=True)(function)
    function = option("--select", dest="select", multiple=True, required=True)(function)
    return option("--resolver-version", required=True)(function)


def build_interface(*, select_resolver=selected_resolver, name="workflow"):
    app = Interface(name, description="Inspect and execute explicit workflow documents.")

    @app.command(name="inspect")
    def inspect_document(path: str):
        """Inspect a passive document without importing any resolver."""
        return {"schema": 1, "status": "inspected", "workflow": load(path).inspect()}

    @app.command(name="list")
    @_selection
    def list_capabilities(*, resolver: str, select: list[str], resolver_version: str):
        """List only explicitly selected operations from a trusted resolver."""
        resolver = select_resolver(resolver, select, resolver_version)
        return {"schema": 1, "status": "listed", "resolver_version": resolver_version,
                "operations": [{"name": name, "input": _schema_json(resolver.describe(name).input_schema),
                                  "output": _schema_json(resolver.describe(name).output_schema)} for name in sorted(set(select))]}

    @app.command(name="run")
    @_selection
    async def run_document(path: str, *, inputs: str, resolver: str, select: list[str],
                           resolver_version: str, checkpoint: str | None = None, pace: str = "auto"):
        """Execute a workflow; an explicit new checkpoint enables durable progress."""
        workflow = load(path)
        values = _inputs(inputs)
        return await execute(workflow, select_resolver(resolver, select, resolver_version), resolver_version=resolver_version,
                             inputs=values, checkpoint=checkpoint, pace=pace)

    @app.command(name="resume")
    @_selection
    async def resume_document(path: str, *, inputs: str, resolver: str, select: list[str],
                              resolver_version: str, checkpoint: str, pace: str = "auto",
                              retry: bool = False, restart: bool = False):
        """Resume existing progress; retry/restart are explicit recovery decisions."""
        workflow = load(path)
        values = _inputs(inputs)
        return await execute(workflow, select_resolver(resolver, select, resolver_version), resolver_version=resolver_version,
                             inputs=values, checkpoint=checkpoint, resume=True, pace=pace, retry=retry, restart=restart)

    @app.command(name="terminal")
    @_selection
    async def terminal_document(path: str, *, inputs: str, resolver: str, select: list[str],
                                resolver_version: str, checkpoint: str):
        """Open the optional Carets frontend on a supported POSIX terminal."""
        from .terminal import run_terminal

        workflow = load(path)
        values = _inputs(inputs)
        return await run_terminal(workflow, select_resolver(resolver, select, resolver_version), resolver_version=resolver_version,
                                  inputs=values, checkpoint=checkpoint)

    return app


def main(argv=None, *, select_resolver=selected_resolver, name="workflow"):
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = build_interface(select_resolver=select_resolver, name=name).invoke(argv)
        if result is not None:
            sys.stdout.buffer.write(canonical(result) + b"\n")
            sys.stdout.buffer.flush()
    except Exception as error:
        record = {"schema": 1, "status": "error", "error": type(error).__name__, "message": str(error)}
        sys.stderr.buffer.write(b"\n" + canonical(record) + b"\n")
        sys.stderr.buffer.flush()
        raise SystemExit(2 if isinstance(error, UsageError) else 1) from None
