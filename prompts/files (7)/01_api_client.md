Build a Python Hightouch API client class for a Databricks plugin.
Methods:
- get_sync(sync_id: str) -> dict — GET /api/v1/syncs/{sync_id}, returns sync metadata
- trigger_sync(sync_id: str, full_resync: bool = False) -> str — POST /api/v1/syncs/{sync_id}/trigger, returns sync_request_id
- get_sync_request(sync_id: str, sync_request_id: str) -> dict — GET /api/v1/syncs/{sync_id}/sync_requests/{sync_request_id}, returns status and counts
- get_latest_sync_request(sync_id: str) -> dict — GET /api/v1/syncs/{sync_id}/sync_requests?limit=1, returns most recent run

Auth via Bearer token (api_key). Base URL https://api.hightouch.com.
Raises HightouchAPIError on non-2xx. No retries yet.
