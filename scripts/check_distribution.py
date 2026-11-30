"""Check distribution allowlists and execute an isolated installed package."""

import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile

PACKAGE_FILES = {
    "__init__.py", "__main__.py", "cli.py", "control.py", "definitions.py",
    "errors.py", "expressions.py", "operations.py", "pipeline.py", "workflow.py", "application.py", "workflow_cli.py", "terminal.py", "_validation.py", "_budget.py", "py.typed", "runtime.py", "storage.py", "values.py",
}
SUPPORT_FILES = {
    "LICENSE.md", "README.md", "pyproject.toml", "pyproject.toml.orig", "PKG-INFO",
    *{f"specification/{name}.schema.json" for name in ("contract", "expression", "operation", "workflow", "sequence", "execution")},
    "specification/semantics.md", "conformance/values.json", "docs/storage.md", "examples/__init__.py", "examples/greeting.py", "examples/text.json", "examples/text.toml", "examples/text_operations.py",
    "docs/releasing.md", "docs/provenance.md", "docs/sequences.md", "docs/workflows.md", "docs/terminal.md", "terminal_tests/test_terminal.py",
    "scripts/check_distribution.py", "scripts/check_specification.py", "tests/lifecycle_worker.py",
    *{f"tests/test_{name}.py" for name in ("async", "cli", "composites", "conformance", "definitions", "documentation", "execution_limits", "expressions", "operation_boundaries", "operations", "pipeline", "pipeline_execution", "pipeline_recovery", "workflow", "workflow_cli", "application", "runtime", "storage")},
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(command, *, cwd, environment):
    result = subprocess.run([str(part) for part in command], cwd=cwd, env=environment,
                            capture_output=True, text=True, timeout=120)
    require(result.returncode == 0, f"Command failed: {command[0]}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def check(directory, tag=None):
    wheels, sources = list(directory.glob("*.whl")), list(directory.glob("*.tar.gz"))
    require(len(wheels) == len(sources) == 1, "Use a directory containing exactly one wheel and one sdist")
    wheel, source = wheels[0].resolve(), sources[0].resolve()
    with zipfile.ZipFile(wheel) as archive:
        names = [item.filename for item in archive.infolist() if not item.is_dir()]
        require(len(names) == len(set(names)), "Duplicate wheel paths")
        metadata_paths = [name for name in names if name.endswith(".dist-info/METADATA")]
        require(len(metadata_paths) == 1, "Expected exactly one wheel metadata file")
        metadata_path = metadata_paths[0]
        info = metadata_path.rsplit("/", 1)[0]
        metadata = BytesParser().parsebytes(archive.read(metadata_path))
        require(metadata["Name"] == "function-sequence" and metadata["Requires-Python"] == ">=3.11", "Unexpected metadata")
        require(info == f"function_sequence-{metadata['Version']}.dist-info", "Wheel identity mismatch")
        if tag is not None:
            require(tag == f"v{metadata['Version']}", "Release tag must match the distribution version")
        require(all("extra ==" in item for item in metadata.get_all("Requires-Dist", [])), "Base runtime dependencies must remain empty")
        allowed = {f"function_sequence/{name}" for name in PACKAGE_FILES} | {
            f"{info}/{name}" for name in ("METADATA", "WHEEL", "RECORD", "entry_points.txt", "licenses/LICENSE.md")}
        require(set(names) == allowed, "Wheel file allowlist mismatch")
        require("function-sequence = function_sequence.cli:main" in archive.read(f"{info}/entry_points.txt").decode(), "Console entry missing")
        package = {name: archive.read(f"function_sequence/{name}") for name in PACKAGE_FILES}
        records = list(csv.reader(StringIO(archive.read(f"{info}/RECORD").decode())))
        require({row[0] for row in records} == allowed and len(records) == len(allowed), "Invalid RECORD paths")
        for path, digest, size in records:
            if path.endswith("/RECORD"):
                require(not digest and not size, "RECORD must omit its own hash")
            else:
                payload = archive.read(path)
                expected = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).decode().rstrip("=")
                require(digest == expected and size == str(len(payload)), "Wheel RECORD hash mismatch")
    with tarfile.open(source) as archive:
        members = archive.getmembers()
        require(all(member.isfile() or member.isdir() for member in members), "Unexpected sdist member type")
        paths = [member.name for member in members if member.isfile()]
        require(len(paths) == len(set(paths)), "Duplicate sdist paths")
        prefix = f"function_sequence-{metadata['Version']}/"
        require(all(path.startswith(prefix) for path in paths), "Unexpected sdist root")
        contents = {path.removeprefix(prefix): archive.extractfile(path).read() for path in paths}
        require(set(contents) == SUPPORT_FILES | {f"src/function_sequence/{name}" for name in PACKAGE_FILES}, "Sdist file allowlist mismatch")
        for name, payload in package.items():
            require(contents[f"src/function_sequence/{name}"] == payload, "Wheel/source implementation mismatch")
        source_metadata = BytesParser().parsebytes(contents["PKG-INFO"])
        require(source_metadata["Version"] == metadata["Version"] and all("extra ==" in item for item in source_metadata.get_all("Requires-Dist", [])), "Sdist metadata mismatch")
        project = tomllib.loads(contents["pyproject.toml"].decode())["project"]
        require(project["name"] == "function-sequence" and project["version"] == metadata["Version"], "Source project identity mismatch")
    environment = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        environment.pop(key, None)
    environment["PYTHONNOUSERSITE"] = "1"
    with tempfile.TemporaryDirectory(prefix="function-sequence-distribution-") as temporary:
        root = Path(temporary)
        installation = root / "environment"
        venv.EnvBuilder(with_pip=True).create(installation)
        binary = installation / ("Scripts" if os.name == "nt" else "bin")
        python = binary / ("python.exe" if os.name == "nt" else "python")
        console = binary / ("function-sequence.exe" if os.name == "nt" else "function-sequence")
        working = root / "working"
        working.mkdir()
        run([python, "-m", "pip", "install", "--no-deps", "--no-index", wheel], cwd=working, environment=environment)
        smoke = 'import importlib.util; assert importlib.util.find_spec("func_seq") is None; from importlib.metadata import requires; from function_sequence import Script; assert all("extra ==" in item for item in (requires("function-sequence") or [])); assert Script("smoke").run().status == "completed"'
        run([python, "-I", "-c", smoke], cwd=working, environment=environment)
        run([console, "--help"], cwd=working, environment=environment)
        run([python, "-I", "-m", "function_sequence", "--help"], cwd=working, environment=environment)
        (working / "fixture.py").write_text('''from pathlib import Path
from function_sequence import Script
def first():
    with Path("calls.txt").open("a") as stream: stream.write("first\\n")
    return {"value": "private-result"}
def second(value):
    with Path("calls.txt").open("a") as stream: stream.write("second\\n")
    return value
script = Script("installed")
ref = script.add_function(first)
script.add_function(second, ref["value"])
''')
        invocation = [console, "run", "fixture:script", "--checkpoint", "fixture.progress.json"]
        first = json.loads(run([*invocation, "--pace", "function"], cwd=working, environment=environment))
        require(first["status"] == "paused", "Installed function pacing failed")
        for _ in range(2):
            complete = json.loads(run(invocation, cwd=working, environment=environment))
            require(complete["status"] == "completed", "Installed resume failed")
        require((working / "calls.txt").read_text().splitlines() == ["first", "second"], "Installed resume replayed actions")
        status = run([console, "status", "fixture.progress.json"], cwd=working, environment=environment)
        require("private-result" not in status, "Status exposed saved outputs")
        run([console, "delete", "fixture.progress.json"], cwd=working, environment=environment)
        require(not (working / "fixture.progress.json").exists(), "Installed delete failed")
        extracted = root / "source"
        for path, payload in contents.items():
            destination = extracted / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        run([python, "-I", "-m", "unittest", "discover", "-s", extracted / "tests", "-v"], cwd=extracted, environment=environment)
    print("Distribution allowlists, hashes, source parity and isolated installed tests passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--tag", default=os.environ.get("RELEASE_TAG") or None,
                        help="require the release tag to equal v plus the package version")
    arguments = parser.parse_args()
    check(arguments.directory, arguments.tag)
