# Passive workflows and explicit hosts

Install `function-sequence[cli]` for the optional workflow commands. The native Script commands remain available in the dependency-free base package.

```sh
function-sequence workflow inspect examples/text.json
function-sequence workflow list --resolver examples.text_operations:resolver --select text.normalize --select text.report --resolver-version text-v1
function-sequence workflow run examples/text.json --inputs inputs.json --resolver examples.text_operations:resolver --select text.normalize --select text.report --resolver-version text-v1
```

Inputs use `{"schema":1,"inputs":{"text":" Hello WORLD "}}`. The resolver is an explicitly selected trusted Python object. Loading it can execute ordinary Python imports; inspecting a workflow imports no resolver. Exact operation selection is required for list/run/resume/terminal. Hidden Moves providers are configured by its optional composition integration, outside the independent core.

A new `--checkpoint progress.json --pace function` run pauses after one operation. `workflow resume` uses the same document, resolver version, inputs and checkpoint. `--retry` and `--restart` explicitly permit repetition after uncertainty. Changed identities fail; ordinary resume does not replay completed work. No automatic rollback or retry is provided.

Outcomes are schema-1 UTF-8 JSON on stdout, including status, fingerprint, completed IDs, results, explicit outputs and run ID. Paused outputs are null. Trusted operation diagnostics go to stderr. Errors end with a schema-1 JSON stderr record and a nonzero status; CLI usage returns 2. Help is on stderr. Application hosts can call `function_sequence.application.execute` directly without stdin, terminal or signal ownership.

The optional terminal profile reuses Carets and the same application API. Core imports do not open a session. Nested composite invocation initially has one parent recovery boundary and a shared finite operation/nesting budget; retry may repeat inner effects. Numerical tensors, models and native resource handles remain outside JSON progress.
