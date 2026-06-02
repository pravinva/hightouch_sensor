"""Hightouch helper functions for Databricks Workflows.

These functions can be used as Python function tasks in Databricks Workflows.
They are also compatible with Databricks Genie Code for natural language invocation.
"""

import json
from typing import Optional

from .client import HightouchClient

try:
    from databricks.sdk.runtime import dbutils  # type: ignore
except Exception:
    dbutils = None


def _set_task_value(key: str, value: str) -> None:
    if dbutils is None:
        return
    try:
        dbutils.jobs.taskValues.set(key=key, value=value)
    except Exception:
        pass


def trigger_hightouch_sync(
    conn_id: str,
    sync_id: str,
    full_resync: bool = False,
    api_key: str = "",
) -> str:
    """Trigger a Hightouch sync and return the sync request ID.

    This function starts a Hightouch sync run and returns a sync_request_id
    that can be used to monitor the sync progress with HightouchSyncSensor.

    Args:
        conn_id: Unity Catalog Connection ID or secret scope name for authentication
        sync_id: Hightouch sync ID (found in Hightouch UI URL)
        full_resync: If True, performs full resync instead of incremental (default: False)
        api_key: Optional API key (overrides UC secrets, for testing)

    Returns:
        sync_request_id: Unique ID for this sync run (pass to sensor for monitoring)

    Example (Databricks Workflow YAML):
        tasks:
          - task_key: trigger_sync
            python_task:
              python_function: trigger_hightouch_sync
              parameters:
                conn_id: "hightouch"
                sync_id: "123456"
                full_resync: false

    Example (Genie Code natural language):
        "Trigger hightouch sync 123456 using connection hightouch"
        "Run full resync for hightouch sync 123456"

    Example (Python notebook):
        from hightouch_databricks_plugin import trigger_hightouch_sync

        sync_request_id = trigger_hightouch_sync(
            conn_id="hightouch",
            sync_id="123456",
            full_resync=False
        )
        print(f"Started sync request: {sync_request_id}")
    """
    client = HightouchClient(api_key=api_key or None, conn_id=conn_id)
    sync_request_id = client.trigger_sync(sync_id=sync_id, full_resync=full_resync)
    _set_task_value("sync_request_id", sync_request_id)
    _set_task_value("sync_id", str(sync_id))
    return sync_request_id


def get_hightouch_sync_status(
    conn_id: str,
    sync_id: str,
    api_key: str = "",
) -> str:
    """Get the current status and metrics of a Hightouch sync's latest run.

    Returns summary information about the most recent sync run including
    status, row counts, and any error messages.

    Args:
        conn_id: Unity Catalog Connection ID or secret scope name
        sync_id: Hightouch sync ID
        api_key: Optional API key (overrides UC secrets, for testing)

    Returns:
        JSON string with structure:
        {
            "status": "success" | "failed" | "running" | "queued" | "warning",
            "last_run_at": "2024-01-15T10:30:00Z",
            "rows_added": 100,
            "rows_updated": 50,
            "rows_removed": 10,
            "error_message": null
        }

    Example (Genie Code):
        "Get status of hightouch sync 123456"
        "Show me the latest run status for hightouch sync 123456"

    Example (Python notebook):
        from hightouch_databricks_plugin import get_hightouch_sync_status
        import json

        status_json = get_hightouch_sync_status(
            conn_id="hightouch",
            sync_id="123456"
        )
        status = json.loads(status_json)
        print(f"Sync status: {status['status']}")
        print(f"Rows added: {status['rows_added']}")
    """
    client = HightouchClient(api_key=api_key or None, conn_id=conn_id)
    latest_request = client.get_latest_sync_request(sync_id=sync_id)

    result = {
        "status": latest_request.get("status", "unknown"),
        "last_run_at": latest_request.get("finished_at") or latest_request.get("started_at"),
        "rows_added": latest_request.get("rows_added", 0),
        "rows_updated": latest_request.get("rows_updated", 0),
        "rows_removed": latest_request.get("rows_removed", 0),
        "error_message": latest_request.get("error_message"),
    }

    return json.dumps(result, indent=2)


def get_hightouch_sync_result(
    conn_id: str,
    sync_id: str,
    sync_request_id: str,
    api_key: str = "",
) -> str:
    """Get detailed results for a specific Hightouch sync run.

    Returns comprehensive metrics for a particular sync request including
    row counts, error counts, completion ratio, and error messages.

    Args:
        conn_id: Unity Catalog Connection ID or secret scope name
        sync_id: Hightouch sync ID
        sync_request_id: Sync request ID (from trigger_hightouch_sync)
        api_key: Optional API key (overrides UC secrets, for testing)

    Returns:
        JSON string with structure:
        {
            "status": "success" | "failed" | "warning" | ...,
            "rows_added": 100,
            "rows_updated": 50,
            "rows_removed": 10,
            "error_rows": 2,
            "completion_ratio": 0.98,
            "error_message": null
        }

    Example (Databricks Workflow YAML):
        tasks:
          - task_key: get_results
            depends_on:
              - task_key: wait_for_sync
            python_task:
              python_function: get_hightouch_sync_result
              parameters:
                conn_id: "hightouch"
                sync_id: "123456"
                sync_request_id: "{{tasks.trigger_sync.values.sync_request_id}}"

    Example (Genie Code):
        "Get results for hightouch sync request req_abc123"
        "Show me the detailed results of sync 123456 request req_abc123"

    Example (Python notebook):
        from hightouch_databricks_plugin import get_hightouch_sync_result
        import json

        result_json = get_hightouch_sync_result(
            conn_id="hightouch",
            sync_id="123456",
            sync_request_id="req_abc123"
        )
        result = json.loads(result_json)
        print(f"Status: {result['status']}")
        print(f"Completion: {result['completion_ratio']:.0%}")
        print(f"Error rows: {result['error_rows']}")
    """
    client = HightouchClient(api_key=api_key or None, conn_id=conn_id)
    sync_request = client.get_sync_request(sync_id=sync_id, sync_request_id=sync_request_id)

    result = {
        "status": sync_request.get("status", "unknown"),
        "rows_added": sync_request.get("rows_added", 0),
        "rows_updated": sync_request.get("rows_updated", 0),
        "rows_removed": sync_request.get("rows_removed", 0),
        "error_rows": sync_request.get("error_rows", 0),
        "completion_ratio": sync_request.get("completion_ratio", 0),
        "error_message": sync_request.get("error_message"),
    }

    return json.dumps(result, indent=2)
