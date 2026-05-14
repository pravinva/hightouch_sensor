Write pytest unit tests for HightouchSyncSensor, trigger_hightouch_sync, get_hightouch_sync_status, and get_hightouch_sync_result.
Mock HightouchClient throughout. No live API calls.

Cover:
- trigger_hightouch_sync: returns sync_request_id, full_resync=True passes correct payload
- get_hightouch_sync_status: returns correct JSON structure
- get_hightouch_sync_result: returns correct JSON structure including error_rows
- HightouchSyncSensor.poll(): success -> True, warning -> True with log message, queued -> False, running -> False, interrupted -> False, failed -> raises HightouchSyncError, cancelled -> raises HightouchSyncError
- Retry: 429 retries 3x with backoff then raises
- Retry: 5xx retries 3x then raises
- 4xx raises immediately without retry
