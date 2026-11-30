"""Explicit immutable operation contracts and native Python resolution."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import inspect
from types import MappingProxyType, UnionType
from typing import Any, Literal, Protocol, Union, get_args, get_origin, get_type_hints, runtime_checkable

from ._validation import check_schema, validate_value
from ._budget import consume_operation, execution_scope
from .definitions import _identifier, _is_async_callable
from .errors import DefinitionError
from .expressions import canonical, copy_json


def schema_json(value):
    if isinstance(value, Mapping):
        return {key: schema_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [schema_json(item) for item in value]
    return value


def _immutable(value):
    if type(value) is dict:
        return MappingProxyType({key: _immutable(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_immutable(item) for item in value)
    return value


def validate_json_value(schema, value, path="$value"):
    schema = schema_json(schema)
    check_schema(schema)
    value = copy_json(value)
    validate_value(schema, value, path)
    return value


def _annotation_schema(annotation):
    if annotation in (inspect.Signature.empty, Any):
        return {}
    if annotation is None or annotation is type(None):
        return {"type": "null"}
    primitive = {str: "string", bool: "boolean", int: "integer", float: "number", list: "array", dict: "object"}
    if annotation in primitive:
        return {"type": primitive[annotation]}
    origin, args = get_origin(annotation), get_args(annotation)
    if origin in (Union, UnionType):
        return {"anyOf": [_annotation_schema(item) for item in args]}
    if origin is Literal:
        return {"enum": list(args)}
    if origin is list:
        return {"type": "array", "items": _annotation_schema(args[0]) if args else {}}
    if origin is dict and (not args or args[0] is str):
        return {"type": "object", "additionalProperties": _annotation_schema(args[1]) if args else {}}
    # Native callables may omit a portable annotation contract. Callers can
    # supply explicit schemas; native execution does not require a model system.
    return {}


def _signature_contract(function):
    signature = inspect.signature(function)
    try:
        hints = get_type_hints(function)
    except Exception:
        hints = {}
    properties, required, additional = {}, [], False
    for name, parameter in signature.parameters.items():
        if parameter.kind in (parameter.POSITIONAL_ONLY, parameter.VAR_POSITIONAL):
            raise DefinitionError("Resolved operations require keyword arguments; use Script for positional calls")
        if parameter.kind is parameter.VAR_KEYWORD:
            additional = True
            continue
        properties[name] = _annotation_schema(hints.get(name, parameter.annotation))
        if parameter.default is parameter.empty:
            required.append(name)
    return signature, {"type": "object", "properties": properties, "required": required,
                       "additionalProperties": additional}, _annotation_schema(hints.get("return", signature.return_annotation))


@dataclass(frozen=True, init=False)
class Operation:
    name: str
    version: str
    input_schema: Mapping
    output_schema: Mapping | None
    is_async: bool
    _function: Any
    _signature: inspect.Signature
    _serializer: Any

    def __init__(self, name, function, *, version="1", input_schema=None,
                 output_schema=None, is_async=None, serializer=None):
        if type(name) is not str or not name or len(name) > 512:
            raise DefinitionError("Operation names require 1–512 characters")
        copy_json(name)
        _identifier(version)
        if not callable(function):
            raise DefinitionError("An operation requires an explicit callable")
        signature, inferred_input, inferred_output = _signature_contract(function)
        input_schema = copy_json(schema_json(inferred_input if input_schema is None else input_schema))
        output_schema = copy_json(schema_json(inferred_output if output_schema is None else output_schema))
        check_schema(input_schema)
        check_schema(output_schema)
        if input_schema.get("type") != "object":
            raise DefinitionError("Operation inputs require an object contract")
        asynchronous = _is_async_callable(function) if is_async is None else is_async
        if type(asynchronous) is not bool or (serializer is not None and not callable(serializer)):
            raise DefinitionError("Use a boolean async flag and a callable result serializer")
        for key, value in (("name", name), ("version", version), ("input_schema", _immutable(input_schema)),
                           ("output_schema", _immutable(output_schema)), ("is_async", asynchronous),
                           ("_function", function), ("_signature", signature), ("_serializer", serializer)):
            object.__setattr__(self, key, value)
        canonical(self.describe())

    def describe(self):
        return {"id": self.name, "version": self.version, "input": schema_json(self.input_schema),
                "output": schema_json(self.output_schema), "async": self.is_async}

    def validate_shape(self, names):
        try:
            self._signature.bind(**dict.fromkeys(names))
        except TypeError as error:
            raise DefinitionError(str(error)) from error

    def validate(self, arguments):
        value = validate_json_value(self.input_schema, arguments, "$arguments")
        self.validate_shape(value)
        return value

    def invoke(self, arguments):
        values = self.validate(arguments)
        consume_operation()
        return self._function(**values)

    def serialize_result(self, result):
        if self._serializer is not None:
            result = self._serializer(result)
        return validate_json_value(self.output_schema, result, "$result")

    async def ainvoke(self, arguments):
        with execution_scope():
            result = self.invoke(arguments)
            if inspect.isawaitable(result):
                result = await result
            return self.serialize_result(result)


@runtime_checkable
class Resolver(Protocol):
    def resolve(self, name: str) -> Operation:
        """Return only an explicitly selected operation."""
        ...


class NativeResolver:
    """Snapshot explicitly supplied ordinary functions or contracted operations."""

    def __init__(self, operations: Mapping[str, Any], *, version="1"):
        _identifier(version)
        if not isinstance(operations, Mapping):
            raise DefinitionError("Supply an explicit mapping of operation names")
        selected = {}
        for name, function in operations.items():
            operation = function if isinstance(function, Operation) else Operation(name, function, version=version)
            if operation.name != name:
                raise DefinitionError("Operation mapping name does not match its identity")
            selected[name] = operation
        self._operations = MappingProxyType(selected)
        self.version = version

    def resolve(self, name):
        try:
            return self._operations[name]
        except KeyError as error:
            raise DefinitionError(f"Operation {name!r} is not selected") from error

    def describe(self, name):
        return self.resolve(name)

    def invoke(self, name, arguments):
        return self.resolve(name).invoke(arguments)

    def serialize_result(self, name, result):
        return self.resolve(name).serialize_result(result)

    def definitions(self):
        return tuple(self._operations[name] for name in sorted(self._operations))
