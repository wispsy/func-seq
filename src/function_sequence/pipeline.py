"""Immutable explicit pipelines over application-supplied operation resolution."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import inspect

from .definitions import Script, _identifier as identifier
from .errors import DefinitionError, PipelineError, StepError, StepFailedError, ResolutionError
from .expressions import Input, Ref, _Array, _Object, MAX_STEPS, canonical, copy_json, expression, freeze, references, resolve, thaw
from .operations import NativeResolver, Operation, Resolver, schema_json as _schema_json, validate_json_value


@dataclass(frozen=True, init=False)
class Step:
    id: str
    operation: str
    _arguments: _Object

    def __init__(self, id: str, operation: str, arguments: dict):
        identifier(id)
        if type(operation) is not str or not operation or len(operation) > 512:
            raise DefinitionError("A step requires a bounded operation name")
        if type(arguments) is not dict:
            raise DefinitionError("Step arguments must be an object")
        object.__setattr__(self, "id", id)
        object.__setattr__(self, "operation", operation)
        object.__setattr__(self, "_arguments", freeze(arguments))
        canonical(expression(self._arguments))

    @property
    def arguments(self):
        return thaw(self._arguments)


@dataclass(frozen=True, init=False)
class Pipeline:
    name: str
    version: str
    steps: tuple[Step, ...]
    _outputs: _Object

    def __init__(self, name: str, *, version: str, steps: tuple[Step, ...], outputs: dict):
        identifier(name)
        identifier(version)
        if type(steps) is not tuple or not 1 <= len(steps) <= MAX_STEPS or any(type(step) is not Step for step in steps):
            raise DefinitionError(f"A pipeline requires a tuple of 1–{MAX_STEPS} Steps")
        previous = set()
        for step in steps:
            if step.id in previous:
                raise DefinitionError(f"Duplicate step {step.id!r}")
            for ref in references(step._arguments):
                if isinstance(ref, Ref) and ref.step_id not in previous:
                    raise DefinitionError(f"step {step.id!r}: reference must name an earlier step: {ref.step_id!r}")
            previous.add(step.id)
        if type(outputs) is not dict:
            raise DefinitionError("Outputs must be an explicit object")
        frozen = freeze(outputs)
        if any(isinstance(ref, Ref) and ref.step_id not in previous for ref in references(frozen)):
            raise DefinitionError("Output reference names an unknown step")
        for key, value in (("name", name), ("version", version), ("steps", steps), ("_outputs", frozen)):
            object.__setattr__(self, key, value)
        canonical(self.manifest)

    @property
    def outputs(self):
        return thaw(self._outputs)

    @property
    def manifest(self):
        return {"schema": 2, "name": self.name, "version": self.version,
                "steps": [{"id": step.id, "operation": step.operation,
                           "arguments": expression(step._arguments)} for step in self.steps],
                "outputs": expression(self._outputs)}

    def bind(self, resolver: Resolver, *, resolver_version: str) -> BoundPipeline:
        return BoundPipeline(self, resolver, resolver_version)


def _partial(schema, value, inputs=None):
    """Validate known portions; unknown producer values are checked at invocation."""
    if isinstance(value, Ref):
        return
    if isinstance(value, Input):
        if inputs is not None:
            validate_json_value(schema, resolve(value, inputs, {}))
        return
    if "anyOf" in schema:
        for branch in schema["anyOf"]:
            try:
                _partial(branch, value, inputs)
                break
            except (ValueError, TypeError):
                pass
        else:
            raise DefinitionError("Mapping does not match any declared type")
    if isinstance(value, _Object):
        values = dict(value.items)
        if "type" in schema:
            validate_json_value({"type": schema["type"]}, {})
        if any(name not in values for name in schema.get("required", ())):
            raise DefinitionError("A required argument is missing")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, item in value.items:
            if key not in properties and additional is False:
                raise DefinitionError(f"Unexpected argument {key!r}")
            _partial(properties.get(key, additional if isinstance(additional, dict) else {}), item, inputs)
    elif isinstance(value, _Array):
        if "type" in schema:
            validate_json_value({"type": schema["type"]}, [])
        for item in value.items:
            _partial(schema.get("items", {}), item, inputs)
    else:
        validate_json_value(schema, value)
    if not tuple(references(value)):
        validate_json_value(schema, thaw(value))


@dataclass(frozen=True)
class Result:
    """A run's caller-owned JSON snapshots."""

    results: dict
    outputs: dict


@dataclass(frozen=True, init=False)
class BoundPipeline:
    definition: Pipeline
    resolver: Resolver
    resolver_version: str

    def __init__(self, definition, resolver, resolver_version):
        if not isinstance(resolver, Resolver):
            raise DefinitionError("Bind an explicitly selected Resolver")
        identifier(resolver_version)
        selected = {}
        for step in definition.steps:
            try:
                operation = resolver.resolve(step.operation)
                if not isinstance(operation, Operation):
                    raise DefinitionError("Resolvers must return an Operation")
                selected[step.operation] = operation
            except Exception as error:
                raise StepError(step, str(error)) from error
        resolver = NativeResolver(selected, version=resolver_version)
        for step in definition.steps:
            try:
                operation = resolver.resolve(step.operation)
                operation.validate_shape(step.arguments)
                schema = _schema_json(operation.input_schema)
                _partial(schema, step._arguments)
            except Exception as error:
                raise StepError(step, str(error)) from error
        object.__setattr__(self, "definition", definition)
        object.__setattr__(self, "resolver", resolver)
        object.__setattr__(self, "resolver_version", resolver_version)
        canonical(self.manifest)

    @property
    def manifest(self):
        names = sorted({step.operation for step in self.definition.steps})
        return {"definition": self.definition.manifest, "resolver_version": self.resolver_version,
                "operations": [self.resolver.resolve(name).describe() for name in names]}

    @property
    def fingerprint(self):
        return hashlib.sha256(canonical(self.manifest)).hexdigest()

    def prepare(self, inputs: dict):
        if type(inputs) is not dict:
            raise PipelineError("Run inputs must be a JSON object")
        inputs = copy_json(inputs)
        for step in self.definition.steps:
            try:
                _partial(_schema_json(self.resolver.describe(step.operation).input_schema), step._arguments, inputs)
            except Exception as error:
                raise StepError(step, str(error)) from error
        for ref in references(self.definition._outputs):
            if isinstance(ref, Input):
                resolve(ref, inputs, {})
        return inputs

    def finish(self, inputs, results):
        return Result(copy_json(results), resolve(self.definition._outputs, inputs, results))

    def as_operation(self, name=None, *, input_schema, output_schema):
        """Expose this bound composition through the ordinary operation contract."""
        asynchronous = any(self.resolver.describe(step.operation).is_async for step in self.definition.steps)
        def invoke(**arguments):
            return self.run(arguments).outputs
        async def ainvoke(**arguments):
            return (await self.arun(arguments)).outputs
        return Operation(name or self.definition.name, ainvoke if asynchronous else invoke,
                         version=self.fingerprint, input_schema=input_schema,
                         output_schema=output_schema, is_async=asynchronous)

    def compile(self, inputs, *, asynchronous=False):
        """Create a fresh Script; its public runners own pacing and recovery."""
        return compile_script(self, inputs, asynchronous=asynchronous)

    def run(self, inputs: dict) -> Result:
        inputs = self.prepare(inputs)
        try:
            progress = self.compile(inputs).run()
        except (StepFailedError, ResolutionError) as error:
            _raise_pipeline_error(self, error)
        return self.finish(inputs, progress.results)

    async def arun(self, inputs: dict) -> Result:
        inputs = self.prepare(inputs)
        try:
            progress = await self.compile(inputs, asynchronous=True).arun()
        except (StepFailedError, ResolutionError) as error:
            _raise_pipeline_error(self, error)
        return self.finish(inputs, progress.results)


def _mapping(value, inputs):
    if isinstance(value, Input):
        return resolve(value, inputs, {})
    if isinstance(value, Ref):
        return value
    if isinstance(value, _Object):
        return {key: _mapping(item, inputs) for key, item in value.items}
    if isinstance(value, _Array):
        return [_mapping(item, inputs) for item in value.items]
    return value


def _wrapper(bound, step, asynchronous):
    def invoke(arguments):
        try:
            result = bound.resolver.invoke(step.operation, arguments)
            if inspect.isawaitable(result):
                if inspect.iscoroutine(result):
                    result.close()
                raise DefinitionError("Operation returned an awaitable; use asynchronous execution")
            return copy_json(bound.resolver.serialize_result(step.operation, result))
        except Exception as error:
            raise StepError(step, str(error)) from error

    async def ainvoke(arguments):
        try:
            result = bound.resolver.invoke(step.operation, arguments)
            if inspect.isawaitable(result):
                result = await result
            return copy_json(bound.resolver.serialize_result(step.operation, result))
        except Exception as error:
            raise StepError(step, str(error)) from error
    return ainvoke if asynchronous else invoke


def compile_script(bound: BoundPipeline, inputs: dict, *, asynchronous=False) -> Script:
    if type(asynchronous) is not bool:
        raise DefinitionError("asynchronous must be a boolean")
    inputs = bound.prepare(inputs)
    if not asynchronous and any(bound.resolver.describe(step.operation).is_async for step in bound.definition.steps):
        raise DefinitionError("Async operations require asynchronous execution")
    version = hashlib.sha256(canonical({"pipeline": bound.fingerprint, "inputs": inputs,
                                       "asynchronous": asynchronous})).hexdigest()
    script = Script(bound.definition.name, version=version)
    for step in bound.definition.steps:
        script.add_function(_wrapper(bound, step, asynchronous),
                            _mapping(step._arguments, inputs), step_id=step.id)
    return script


def _raise_pipeline_error(bound, error):
    if isinstance(error, StepFailedError) and isinstance(error.__cause__, StepError):
        step_error = error.__cause__
        raise step_error from step_error.__cause__
    if isinstance(error, ResolutionError):
        for step in bound.definition.steps:
            if step.id == getattr(error, "step_id", None):
                raise StepError(step, str(error)) from error
    raise error
