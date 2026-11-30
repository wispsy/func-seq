"""Immutable explicit mappings over the same strict values and sequence references."""

from dataclasses import dataclass

from .definitions import Ref, _identifier
from .errors import DefinitionError, InvalidValueError, ResolutionError
from .values import copy_json as _copy_json, encode_json

MAX_BYTES = 1_048_576
MAX_DEPTH = 32
MAX_STEPS = 256


def canonical(value):
    return encode_json(value, max_bytes=MAX_BYTES, max_depth=MAX_DEPTH)


def copy_json(value):
    copied = _copy_json(value, max_depth=MAX_DEPTH)
    canonical(copied)
    return copied


@dataclass(frozen=True)
class Input:
    name: str
    path: tuple[str | int, ...] = ()

    def __post_init__(self):
        _identifier(self.name)
        Ref(self.name, self.path)
        if len(self.path) > MAX_DEPTH:
            raise DefinitionError("Input paths exceed the supported limit")

    def __getitem__(self, part):
        return Input(self.name, (*self.path, part))


@dataclass(frozen=True)
class _Object:
    items: tuple


@dataclass(frozen=True)
class _Array:
    items: tuple


def freeze(value, depth=0):
    if depth > MAX_DEPTH:
        raise DefinitionError("Expression nesting exceeds the supported limit")
    if isinstance(value, (Input, Ref)):
        if len(value.path) > MAX_DEPTH:
            raise DefinitionError("Expression paths exceed the supported limit")
        return value
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise DefinitionError("Object keys must be strings")
        return _Object(tuple((key, freeze(item, depth + 1)) for key, item in value.items()))
    if type(value) is list:
        return _Array(tuple(freeze(item, depth + 1) for item in value))
    try:
        return _copy_json(value, depth, max_depth=MAX_DEPTH)
    except InvalidValueError as error:
        raise DefinitionError(str(error)) from error


def thaw(value):
    if isinstance(value, _Object):
        return {key: thaw(item) for key, item in value.items}
    if isinstance(value, _Array):
        return [thaw(item) for item in value.items]
    return value


def expression(value):
    if isinstance(value, Input):
        return {"input": {"name": value.name, "path": list(value.path)}}
    if isinstance(value, Ref):
        return {"ref": {"step": value.step_id, "path": list(value.path)}}
    if isinstance(value, _Object):
        return {"object": {key: expression(item) for key, item in value.items}}
    if isinstance(value, _Array):
        return {"array": [expression(item) for item in value.items]}
    return {"value": value}


def references(value):
    if isinstance(value, (Input, Ref)):
        yield value
    elif isinstance(value, (_Object, _Array)):
        for item in (item for _, item in value.items) if isinstance(value, _Object) else value.items:
            yield from references(item)


def resolve(value, inputs, results):
    if isinstance(value, (Input, Ref)):
        selected = inputs if isinstance(value, Input) else results
        name = value.name if isinstance(value, Input) else value.step_id
        try:
            selected = selected[name]
            for part in value.path:
                if (type(part) is str and type(selected) is dict) or (type(part) is int and type(selected) is list):
                    selected = selected[part]
                else:
                    raise KeyError(part)
        except (KeyError, IndexError) as error:
            raise ResolutionError("Expression path cannot be resolved") from error
        return copy_json(selected)
    if isinstance(value, _Object):
        return {key: resolve(item, inputs, results) for key, item in value.items}
    if isinstance(value, _Array):
        return [resolve(item, inputs, results) for item in value.items]
    return value
