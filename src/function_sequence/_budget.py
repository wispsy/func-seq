"""Invocation-local limits shared across explicitly nested compositions."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Lock

from .errors import DefinitionError


@dataclass
class _Budget:
    maximum: int
    max_depth: int
    used_steps: int = 0
    lock: Lock = field(default_factory=Lock)

    def consume(self):
        with self.lock:
            if self.used_steps >= self.maximum:
                raise DefinitionError("Composition operation budget exhausted")
            self.used_steps += 1


_current = ContextVar("function_sequence_execution_budget", default=None)


@contextmanager
def execution_scope(*, max_steps=256, max_depth=16):
    """Bound resolved operation calls across nested executions in this context.

    An outer application can select tighter limits. Native Script functions
    remain bounded by their explicit definition; each resolved operation costs
    one step, including a composite and each of its descendant operations.
    """
    if type(max_steps) is not int or type(max_depth) is not int or not 1 <= max_steps <= 1_000_000 or not 1 <= max_depth <= 64:
        raise DefinitionError("Use finite positive execution limits")
    parent = _current.get()
    budget, depth = (_Budget(max_steps, max_depth), 0) if parent is None else parent
    if depth >= budget.max_depth:
        raise DefinitionError("Composition nesting limit exceeded")
    token = _current.set((budget, depth + 1))
    try:
        yield budget
    finally:
        _current.reset(token)


def consume_operation():
    active = _current.get()
    if active is not None:
        active[0].consume()
