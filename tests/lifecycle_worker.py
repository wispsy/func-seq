"""Synthetic effects for actual independent-process checkpoint tests."""

import json
from pathlib import Path
import sys

from function_sequence import NativeResolver, Input, Pipeline, Ref, Step
from function_sequence import compile_script


def effect(value: str, receipt: str) -> str:
    with Path(receipt).open("a", encoding="utf-8") as output:
        output.write(value + "\n")
    return value


def main():
    checkpoint, receipt, mode, resolver_version = sys.argv[1:]
    bound = Pipeline("processes", version="1", steps=(
        Step("first", "effect", {"value": Input("text"), "receipt": receipt}),
        Step("second", "effect", {"value": Ref("first"), "receipt": receipt}),
    ), outputs={"text": Ref("second")}).bind(NativeResolver({"effect": effect}), resolver_version=resolver_version)
    script = compile_script(bound, {"text": "changed" if mode == "input" else "hello"})
    result = script.run(checkpoint=checkpoint, pace="function" if mode == "pause" else "auto")
    print(json.dumps({"status": result.status, "completed": result.completed}))


if __name__ == "__main__":
    main()
