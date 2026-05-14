Using HightouchClient, build three Python Functions (plain typed, no class):

def trigger_hightouch_sync(
    conn_id: str,
    sync_id: str,
    full_resync: bool = False,
) -> str:  # returns sync_request_id, recorded as task value for downstream sensor

def get_hightouch_sync_status(
    conn_id: str,
    sync_id: str,
) -> str:  # returns JSON string of {status, last_run_at, rows_added, rows_updated, rows_removed, error_message}

def get_hightouch_sync_result(
    conn_id: str,
    sync_id: str,
    sync_request_id: str,
) -> str:  # returns JSON string of {status, rows_added, rows_updated, rows_removed, error_rows, completion_ratio, error_message}

All functions type-annotated. Docstrings with natural language Genie Code skill invocation example.
