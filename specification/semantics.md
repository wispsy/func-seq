# Function Sequence semantics, version 1

Function Sequence defines explicit computational composition independently of capability discovery. An application binds trusted operations through a resolver. Definitions and descriptions are passive data; execution belongs to a fresh or explicitly resumed execution instance.

## Values and expressions

Native values are exact JSON types: null, booleans, integers, finite floats, valid Unicode strings, arrays and string-keyed objects. Reject duplicate object keys, nonfinite numbers, lone surrogates and excessive byte/depth budgets. Do not coerce strings, booleans or records into other types. Resource limits are explicit profiles: sequence/checkpoint values retain 4 MiB and depth 64; portable workflow/pipeline definitions use 1 MiB, depth/path 32 and 256 steps.

Expressions are tagged literals, inputs, earlier-step references, objects or arrays. A literal reference-shaped record remains data. Paths select string object keys or nonnegative array indexes; boolean indexes and forward references are invalid. Input and result snapshots cannot be mutated through another execution's values.

## Operations and binding

An operation has an opaque valid-Unicode name of 1–512 characters and an explicit version, an object input contract, an optional output contract, an async flag and an invocation supplied by a resolver. Contracts use the documented JSON Schema subset: type, enum, anyOf, properties, required, additionalProperties and items, with passive descriptive annotations. Reject unsupported schema keywords. Native callables need not declare portable schemas; signature binding still applies. Async functions and async callable instances are classified before synchronous execution begins.

Resolution is explicit and snapshots selected names, contracts and implementations. Creating a workflow must not discover or activate providers. A binding version identifies behavior, resources, defaults and relevant configuration that a definition fingerprint cannot infer. Bindings must be recreated after changing registrations.

Validate all statically known arguments at binding and all known run inputs before any operation starts. Producer-dependent values are validated before the dependent invocation. Outputs are explicit expression mappings; no automatic scalar wrapping, field guessing or schema coercion occurs.

## Definition and execution identity

Definition identity covers versioned expressions, ordering and declared outputs. Binding identity also covers selected operation schemas, versions and async flags. Execution compatibility includes input snapshots and execution mode. Python fingerprints use the documented canonical Python JSON encoding; they are not source authentication. Cross-runtime fingerprint equivalence is deferred until the shared numeric/Unicode vectors qualify it. Portable interoperability must reject unsafe integer conversion rather than silently round values.

## Execution and recovery

Sequence and pipeline execution share one state machine. Script instances retain explicitly selected progress; ordinary bound pipeline calls create fresh state. Sync execution rejects declared async steps before effects. Async execution awaits owned mixed operations sequentially and propagates cancellation. Applications own event loops, authorization, concurrency, resources and cleanup.

Persist the active-step marker before invocation. Commit each copied valid output before starting the next step. Normal resume never repeats completed steps. A crash, exception, cancellation or result-write failure may leave an uncertain effect and requires explicit retry or restart. There is no automatic retry, rollback or exactly-once claim. Invalid, mismatched or missing bound progress fails explicitly.

An exposed nested composite initially forms one parent recovery boundary. Its inner calls have finite shared execution budgets and explicit resolver authority; a parent retry can repeat inner effects. Finer nested checkpointing needs a separate versioned contract.

## Documents and presentation

Workflow schema 2 uses operation identities; schema 1 capability documents are explicitly decoded as data. Unknown versions and keys fail. JSON/TOML parsing, inspection and progress status never import operation implementations. CLI and terminal hosts supply explicit trusted resolvers. Terminal, signal and provider policy stays outside the execution engine.

## Migration

The canonical distribution and command are function-sequence; Python imports use function_sequence. No func_seq, moveset or scriptty namespace or compatibility distribution is shipped. Existing implementations, tests, examples and attribution move to their owning foundation or capability integration. Hypnosis adopts the canonical packages; other consumer adoption and native JavaScript execution remain deferred.
