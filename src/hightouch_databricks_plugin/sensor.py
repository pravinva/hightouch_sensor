"""Hightouch Sync Sensor for Databricks Workflows."""

import logging
from typing import Optional

from .client import HightouchClient
from .exceptions import HightouchSyncError

# Note: In production, import from databricks.sdk.core.sensor
# For development/testing, we define a base Sensor interface
try:
    from databricks.sdk.core.sensor import Sensor  # type: ignore
except ImportError:
    # Fallback for development/testing
    class Sensor:
        """Base Sensor interface for development."""

        def poll(self) -> bool:
            """Poll for task completion.

            Returns:
                True if complete (success), False if still running (defer)

            Raises:
                Exception on terminal failure states
            """
            raise NotImplementedError


logger = logging.getLogger(__name__)


class HightouchSyncSensor(Sensor):
    """Databricks Lakeflow sensor for monitoring Hightouch sync completion.

    Polls a Hightouch sync request until it reaches a terminal state.
    Implements deferrable execution pattern - releases compute while waiting.

    Terminal States:
        - success: Returns True (sync completed successfully)
        - warning: Returns True with logged warning (partial success - some rows failed)
        - failed: Raises HightouchSyncError (sync failed permanently)
        - cancelled: Raises HightouchSyncError (sync was cancelled)

    Transient States (returns False to defer):
        - queued: Sync is queued, not started yet
        - running: Sync is actively running
        - interrupted: Sync was interrupted, will resume

    Example:
        # In Databricks Workflow YAML:
        tasks:
          - task_key: trigger_sync
            python_task:
              python_function: trigger_hightouch_sync
              parameters:
                conn_id: "hightouch"
                sync_id: "123456"

          - task_key: wait_for_sync
            depends_on:
              - task_key: trigger_sync
            sensor_task:
              python_sensor:
                python_class: HightouchSyncSensor
                parameters:
                  conn_id: "hightouch"
                  sync_id: "123456"
                  sync_request_id: "{{tasks.trigger_sync.values.sync_request_id}}"
              polling_interval: 30s
    """

    def __init__(
        self,
        conn_id: str,
        sync_id: str,
        sync_request_id: str,
        api_key: Optional[str] = None,
        polling_interval: int = 30,
    ):
        """Initialize Hightouch Sync Sensor.

        Args:
            conn_id: Unity Catalog Connection ID or secret scope name
            sync_id: Hightouch sync ID
            sync_request_id: Sync request ID (from trigger_hightouch_sync task value)
            api_key: Optional API key (overrides UC secrets, for testing)
            polling_interval: Polling interval in seconds (default: 30)
        """
        self.conn_id = conn_id
        self.sync_id = sync_id
        self.sync_request_id = sync_request_id
        self.polling_interval = polling_interval

        # Initialize Hightouch client
        self.client = HightouchClient(api_key=api_key, conn_id=conn_id)

        logger.info(
            f"HightouchSyncSensor initialized: sync_id={sync_id}, "
            f"sync_request_id={sync_request_id}, polling_interval={polling_interval}s"
        )

    def poll(self) -> bool:
        """Poll Hightouch sync request status.

        Returns:
            True: Sync completed successfully or with warnings (release sensor)
            False: Sync still running (defer execution, release compute)

        Raises:
            HightouchSyncError: On terminal failure states (failed, cancelled)
        """
        # Get current sync request status
        sync_request = self.client.get_sync_request(self.sync_id, self.sync_request_id)
        status = sync_request.get("status", "unknown").lower()

        logger.info(f"Hightouch sync {self.sync_id} request {self.sync_request_id}: status={status}")

        # Success - sync completed successfully
        if status == "success":
            rows_added = sync_request.get("rows_added", 0)
            rows_updated = sync_request.get("rows_updated", 0)
            rows_removed = sync_request.get("rows_removed", 0)
            logger.info(
                f"Hightouch sync completed successfully: "
                f"added={rows_added}, updated={rows_updated}, removed={rows_removed}"
            )
            return True

        # Warning - partial success (some rows failed but sync completed)
        # Treat as success but surface warning in logs
        if status == "warning":
            rows_added = sync_request.get("rows_added", 0)
            rows_updated = sync_request.get("rows_updated", 0)
            error_rows = sync_request.get("error_rows", 0)
            logger.warning(
                f"Hightouch sync completed with WARNINGS: "
                f"added={rows_added}, updated={rows_updated}, errors={error_rows}. "
                f"Some rows failed but sync completed. Check Hightouch UI for error details."
            )
            return True

        # Failed - terminal failure state
        if status == "failed":
            error_message = sync_request.get("error_message", "Unknown error")
            logger.error(f"Hightouch sync FAILED: {error_message}")
            raise HightouchSyncError(
                f"Hightouch sync {self.sync_id} failed: {error_message}",
                response_body=sync_request,
            )

        # Cancelled - sync was cancelled by user
        if status == "cancelled":
            logger.error(f"Hightouch sync was CANCELLED")
            raise HightouchSyncError(
                f"Hightouch sync {self.sync_id} was cancelled",
                response_body=sync_request,
            )

        # Transient states - defer execution (return False to release compute)
        if status in ["queued", "running", "interrupted"]:
            completion_ratio = sync_request.get("completion_ratio", 0)
            logger.info(f"Hightouch sync in progress: status={status}, completion={completion_ratio:.0%}")
            return False

        # Unknown status - log warning and defer (treat as transient)
        logger.warning(f"Unknown Hightouch sync status: {status}. Treating as transient state.")
        return False
