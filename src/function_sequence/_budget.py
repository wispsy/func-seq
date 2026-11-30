"""Invocation-local limits shared across explicitly nested compositions."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Lock

from .errors import DefinitionError, ExecutionLimitError


@dataclass
class _Budget:
    maximum: int
    max_depth: int
    parent: object = None
    used_steps: int = 0
    lock: Lock = field(default_factory=Lock)

    def consume(self):
        with self.lock:
            if self.used_steps >= self.maximum:
                raise ExecutionLimitError("Composition operation budget exhausted")
            if self.parent is not None:
                self.parent.consume()
            self.used_steps += 1


_current = ContextVar("function_sequence_execution_budget", default=None)


@contextmanager
def execution_scope(*, max_steps=None, max_depth=None):
    """Bound resolved operation calls across nested executions in this context.

    An application can select tighter limits at any boundary; descendant calls
    consume both the local budget and every enclosing budget. Native Script functions
    remain bounded by their explicit definition; each resolved operation costs
    one step, including a composite and each of its descendant operations.
    """
    for value, maximum in ((max_steps, 1_000_000), (max_depth, 64)):
        if value is not None and (type(value) is not int or not 1 <= value <= maximum):
            raise DefinitionError("Use finite positive execution limits")
    parent = _current.get()
    if parent is None:
        budget, depth = _Budget(max_steps or 256, max_depth or 16), 0
    else:
        inherited, depth = parent
        if max_steps is None and max_depth is None:
            budget = inherited
        else:
            budget = _Budget(max_steps or inherited.maximum,
                             min(max_depth or inherited.max_depth, inherited.max_depth),
                             parent=inherited)
    if depth >= budget.max_depth:
        raise ExecutionLimitError("Composition nesting limit exceeded")
    token = _current.set((budget, depth + 1))
    try:
        yield budget
    finally:
        _current.reset(token)


def consume_operation():
    active = _current.get()
    if active is not None:
        active[0].consume()
