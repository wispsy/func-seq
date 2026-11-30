"""Public errors without automatic inclusion of application values."""


class ScriptError(Exception):
    """Base error for script definition and execution."""


class PipelineError(ScriptError, ValueError):
    """An explicit composition definition or value is invalid."""


class DefinitionError(PipelineError):
    """The queue cannot be executed as defined."""


class ExecutionLimitError(DefinitionError):
    """A configured composition operation or nesting budget is exhausted."""


class InvalidValueError(PipelineError):
    """A value is not bounded, strict JSON data."""


class ResolutionError(PipelineError):
    """An earlier result does not contain the requested path."""


class BusyError(ScriptError):
    """The script or checkpoint is already in use."""


class CheckpointError(ScriptError):
    """Progress could not be read, validated or safely stored."""


class DefinitionMismatchError(CheckpointError):
    """Progress belongs to a different script definition."""


class RecoveryRequiredError(ScriptError):
    """An uncertain step requires explicit retry or restart."""


class StepFailedError(ScriptError):
    """A callable or its result could not be committed."""

    def __init__(self, step_id: str):
        self.step_id = step_id
        super().__init__(f"Step '{step_id}' did not complete; explicit recovery is required")


class StepError(PipelineError):
    """A selected operation or its mapped value failed."""

    def __init__(self, step, message):
        self.step_id = step.id
        self.operation = step.operation
        super().__init__(f"step {step.id!r} ({step.operation}): {message}")
