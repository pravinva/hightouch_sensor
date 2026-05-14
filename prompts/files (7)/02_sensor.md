Using HightouchClient above, build a HightouchSyncSensor following the Databricks Lakeflow Python Sensor interface:

class HightouchSyncSensor(Sensor):
    conn_id: str
    sync_id: str
    sync_request_id: str  # set after trigger, passed in as task value from upstream function

    def poll(self):
        # True = success, warning (partial success — treat as success, surface warning in logs)
        # False = queued, running, interrupted (transient) -> defer and release compute
        # raise HightouchSyncError on failed, cancelled

poll() returns bool only. Surface warning status message via logging before returning True.
Configurable polling interval (default 30s).
