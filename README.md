# Function Sequence

Define, bind and execute computational compositions independently of capability discovery. Native sequences, explicit pipelines and passive JSON/TOML workflows share one sequential lifecycle with cooperative pause, asynchronous execution and durable recovery.

Python 3.11+; no base runtime dependencies. The distribution and command are `function-sequence`; Python imports use `function_sequence`.

```sh
python -m pip install function-sequence==0.2.0
python -m pip install "function-sequence[cli]==0.2.0"
```

## Compose ordinary functions

```python
from function_sequence import Input, NativeResolver, Pipeline, Ref, Step

def normalize(text: str) -> str:
    return " ".join(text.lower().split())

resolver = NativeResolver({"text.normalize": normalize}, version="text-v1")
definition = Pipeline("text.process", version="1", steps=(
    Step("clean", "text.normalize", {"text": Input("text")}),
), outputs={"text": Ref("clean")})
bound = definition.bind(resolver, resolver_version="text-v1")
assert bound.run({"text": " Hello WORLD "}).outputs == {"text": "hello world"}
```

Definitions snapshot nested mappings. Inputs and earlier results use explicit paths; scalar values are not automatically wrapped or coerced. Binding checks selected operations and known argument shapes. Run preflight checks known inputs before effects; producer-dependent values are checked before their consumer starts. Each ordinary bound invocation has fresh progress and copied results.

`NativeResolver` supports ordinary functions and explicit `Operation` contracts. It checks call signatures and its supported scalar/container annotation schemas. Supply explicit contracts where interoperability requires them. Hidden Moves supplies an optional selected-catalog resolver and typed model conversion; Function Sequence never discovers or imports providers itself.

A bound composition can become a native operation through `bound.as_operation(input_schema=..., output_schema=...)`, then participate in another composition. All nesting uses finite shared execution limits. Applications can tighten local limits without expanding enclosing limits.

## Pause and recover

```python
from function_sequence import Script

def collect():
    return {"text": "hello"}

def display(text):
    return {"displayed": text}

script = Script("greeting", version="1")
collected = script.add_function(collect)
script.add_function(display, collected["text"])
first = script.run(checkpoint="greeting.progress.json", pace="function")
assert first.status == "paused"
complete = script.run(checkpoint="greeting.progress.json")
assert complete.results["display"] == {"displayed": "hello"}
```

`Script` retains explicitly selected progress; `arun()` awaits owned mixed steps sequentially. `bound.compile(inputs, asynchronous=True)` returns the same Script lifecycle for a pipeline. Controls, observers, pacing, checkpoint ownership and explicit recovery belong to that common engine. Applications own their event loops, resources, concurrency and authorization.

Completed work is not replayed by ordinary resume. A crash, exception, cancellation or result-write failure can leave an uncertain external effect; inspect it before explicitly choosing retry or restart. No automatic retry, rollback or exactly-once guarantee is provided. Nested composites initially have one parent recovery boundary, so parent retry can repeat inner effects.

## Passive documents and hosts

The [workflow guide](docs/workflows.md) covers schema-2 JSON/TOML documents, explicit resolvers, native command hosts and the optional Carets frontend. Valuable schema-1 documents are decoded explicitly as data. Parsing and inspection do not discover or invoke implementations.

```sh
function-sequence workflow inspect examples/text.json
function-sequence workflow run examples/text.json --inputs inputs.json --resolver examples.text_operations:resolver --select text.normalize --select text.report --resolver-version text-v1
```

Install `[cli]` for workflow presentation and `[terminal]` on Python 3.14+ for Carets. The base native Script commands remain available without either profile. Imports do not start threads, install signal handlers, open terminals or create progress files.

## Contracts and verification

[Versioned semantics](specification/semantics.md) and local JSON Schemas describe operation contracts, expressions, workflows, native sequence exports and execution records. Resource limits, selection authority and completed-prefix/recovery rules also require semantic checks. Python fingerprint encoding is explicit; cross-runtime fingerprint and execution conformance remain a later track.

```sh
uv run --python 3.11 --locked python -m unittest discover -s tests -v
uv run --python 3.14 --locked --extra terminal python -m unittest discover -s terminal_tests -v
uv run --python 3.11 --locked --group spec python scripts/check_specification.py
uv build --out-dir dist
uv run --python 3.11 --locked python scripts/check_distribution.py dist
```

CI verifies base Linux/macOS/Windows behavior, optional workflow/terminal hosts, local schema conformance and isolated installed artifacts. The base wheel has no mandatory runtime dependencies. Schema qualification uses a development-only validator. See [native sequence details](docs/sequences.md), [storage](docs/storage.md), [releasing](docs/releasing.md) and [source provenance](docs/provenance.md).

Version 0.2.0 consolidates the useful sequence, pipeline and workflow implementations. No `func_seq`, `moveset` or `scriptty` compatibility import/distribution is provided. Hypnosis adopts the new foundation and Hidden Moves integration; other consumer adoption and native JavaScript execution remain separate work.
