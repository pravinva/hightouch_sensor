# THE CODE BELOW IS A PART OF RUNTIME AND NOT INTENDED
# TO BE MODIFIED

import datetime
import importlib
import inspect
import json
from dataclasses import dataclass
from enum import Enum
from typing import Literal, Optional, Protocol, runtime_checkable

__all__ = [
    "SensorResult",
    "Sensor",
    "run_function",
]


@dataclass(frozen=True)
class SensorResult:
    status: Literal["completed", "deferred"]
    defer_for: datetime.timedelta | None = None

    @classmethod
    def completed(cls) -> "SensorResult":
        return cls(status="completed")

    @classmethod
    def deferred(cls, duration: datetime.timedelta) -> "SensorResult":
        return cls(status="deferred", defer_for=duration)


@runtime_checkable
class Sensor(Protocol):
    def poll(self) -> SensorResult: ...


@runtime_checkable
class OperatorV0(Protocol):
    def open(self): ...

    def poll(self) -> SensorResult: ...

    def close(self):
        """Called when operator task completes or errors."""


class Outcome(Enum):
    COMPLETED = "COMPLETED"
    DEFERRED = "DEFERRED"


class _PythonOperatorClientMessage:
    MIME_TYPE = "application/vnd.databricks.pythonoperatortask+json"

    def __init__(self, outcome: Outcome, deferred_duration_millis: Optional[int]):
        self.payload = {"outcome": outcome.name}
        if deferred_duration_millis is not None:
            self.payload["deferred_duration_millis"] = deferred_duration_millis

    def _repr_mimebundle_(self, **kwargs):
        return {self.MIME_TYPE: json.dumps(self.payload)}, {}


def run_function(bindings: dict[str, str]):
    main = bindings["__databricks_main"]
    if not main:
        raise ValueError("__databricks_main is not set")

    parameters = {k: v for k, v in bindings.items() if not k.startswith("__databricks")}
    module_name, callable_name = main.rsplit(".", 1)
    module = importlib.import_module(module_name)
    obj = getattr(module, callable_name)

    if inspect.isfunction(obj):
        _run_callable(obj, parameters)
        return _PythonOperatorClientMessage(Outcome.COMPLETED, None)

    if _is_operator_v0_class(obj):
        instance = _run_callable(obj, parameters)
        from databricks.sdk.runtime import dbutils

        task_key = _get_current_task_key()
        opened = dbutils.jobs.taskValues.get(task_key, "__operator_opened", default="false") == "true"
        if not opened:
            instance.open()
            dbutils.jobs.taskValues.set("__operator_opened", "true")
        try:
            result = instance.poll()
        except Exception:
            instance.close()
            raise
        if result.status == "completed":
            instance.close()
        return _client_message_from_result(result)

    if _is_sensor_class(obj):
        instance = _run_callable(obj, parameters)
        result = instance.poll()
        return _client_message_from_result(result)

    raise ValueError(f"{callable_name} is not a function, Sensor or Operator")


def _client_message_from_result(result: SensorResult) -> _PythonOperatorClientMessage:
    if result.status == "completed":
        return _PythonOperatorClientMessage(Outcome.COMPLETED, None)
    deferred_duration_millis = None
    if result.defer_for:
        deferred_duration_millis = int(result.defer_for.total_seconds() * 1000)
    return _PythonOperatorClientMessage(Outcome.DEFERRED, deferred_duration_millis)


def _get_current_task_key() -> str:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.runtime import dbutils

    run_id = dbutils.notebook.entry_point.getDbutils().notebook().getContext().runId().get()
    w = WorkspaceClient()
    run = w.jobs.get_run(run_id)
    for task in run.tasks:
        if str(task.run_id) == run_id:
            return task.task_key
    raise Exception("failed to resolve task_key")


def _is_sensor_class(obj: object) -> bool:
    return inspect.isclass(obj) and issubclass(obj, Sensor)


def _is_operator_v0_class(obj: object) -> bool:
    return inspect.isclass(obj) and issubclass(obj, OperatorV0)


def _run_callable(obj, parameters: dict[str, str]):
    signature = inspect.signature(obj)
    converted_kwargs: dict[str, object] = {}
    for param in signature.parameters.values():
        if param.kind in [
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
            inspect.Parameter.POSITIONAL_ONLY,
        ]:
            continue
        if param.name in parameters:
            converted_kwargs[param.name] = _convert_parameter(param, parameters[param.name])
    return obj(**converted_kwargs)


def _convert_parameter(param: inspect.Parameter, value: str):
    if param.annotation == str:
        return value
    if param.annotation == int:
        return int(value)
    if param.annotation == float:
        return float(value)
    if param.annotation == bool:
        if value.lower() not in ["true", "false"]:
            raise ValueError(f"Parameter {param.name}: invalid boolean value '{value}'")
        return value.lower() == "true"
    if param.annotation == list:
        result = json.loads(value)
        if not isinstance(result, list):
            raise ValueError(f"Parameter {param.name}: invalid list value '{value}'")
        return result
    if param.annotation == dict:
        result = json.loads(value)
        if not isinstance(result, dict):
            raise ValueError(f"Parameter {param.name}: invalid dict value '{value}'")
        return result
    raise ValueError(
        f"Parameter {param.name}: unsupported type '{param.annotation}',"
        f"only str, int, float, bool, list, and dict are supported."
    )
