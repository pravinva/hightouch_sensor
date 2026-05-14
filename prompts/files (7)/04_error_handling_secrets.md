Extend HightouchClient to load api_key from Databricks UC secret scope "hightouch" via dbutils.secrets.get("hightouch", "api_key").
Fallback to env var HIGHTOUCH_API_KEY for local testing.
Auth via conn_id referencing a Unity Catalog Connection — document that runtime resolves the Bearer token at execution time; raw secret fallback is for local dev only.

Add exponential backoff retry (max 3, base 2s) on:
- 429 Too Many Requests (Hightouch rate limit)
- 5xx server errors

Raise HightouchAPIError immediately on 4xx (permanent errors).
Define HightouchSyncError(HightouchAPIError) for sensor/function to raise on terminal failure states (failed, cancelled).
