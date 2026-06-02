"""Hightouch Sync Sensor for Databricks Python Operator tasks."""

import datetime
import logging

from .client import HightouchClient
from .exceptions import HightouchSyncError

try:
    from python_operator_task import Sensor, SensorResult  # type: ignore
except ImportError:
    class Sensor:
        """Fallback Sensor interface for development."""

        def poll(self):
            raise NotImplementedError

    class SensorResult:
        """Fallback SensorResult for development."""

        @staticmethod
        def completed():
            return True

        @staticmethod
        def deferred(duration):  # noqa: ARG004
            return False


logger = logging.getLogger(__name__)


class HightouchSyncSensor(Sensor):
    """Databricks Python Operator sensor for monitoring Hightouch sync completion.

    Polls a Hightouch sync request until it reaches a terminal state.
    Implements deferrable execution pattern - releases compute while waiting.

    Terminal States:
        - success: Returns completed() (sync completed successfully)
        - warning: Returns completed() with logged warning (partial success)
        - failed: Raises HightouchSyncError (sync failed permanently)
        - cancelled: Raises HightouchSyncError (sync was cancelled)

    Transient States (returns deferred(...)):
        - queued: Sync is queued, not started yet
        - running: Sync is actively running
        - interrupted: Sync was interrupted, will resume

    Example (python_operator_task):
        python_operator_task:
          main: hightouch_databricks_plugin.HightouchSyncSensor
          parameters:
            - name: conn_id
              value: "hightouch"
            - name: sync_id
              value: "123456"
            - name: sync_request_id
              value: "{{tasks.trigger_sync.values.sync_request_id}}"
            - name: polling_interval
              value: "30"
    """

    def __init__(
        self,
        conn_id: str,
        sync_id: str,
        sync_request_id: str,
        api_key: str = "",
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
        self.client = HightouchClient(api_key=api_key or None, conn_id=conn_id)

        logger.info(
            f"HightouchSyncSensor initialized: sync_id={sync_id}, "
            f"sync_request_id={sync_request_id}, polling_interval={polling_interval}s"
        )

    def poll(self):
        """Poll Hightouch sync request status.

        Returns:
            SensorResult.completed(): Sync completed successfully or with warnings
            SensorResult.deferred(): Sync still running (defer execution)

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
            return SensorResult.completed()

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
            return SensorResult.completed()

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
            return SensorResult.deferred(
                duration=datetime.timedelta(seconds=self.polling_interval)
            )

        # Unknown status - log warning and defer (treat as transient)
        logger.warning(f"Unknown Hightouch sync status: {status}. Treating as transient state.")
        return SensorResult.deferred(
            duration=datetime.timedelta(seconds=self.polling_interval)
        )
