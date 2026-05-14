"""Hightouch API Client for Databricks Plugin."""

import os
import time
from typing import Dict, Optional

import requests

from .exceptions import HightouchAPIError


class HightouchClient:
    """Python client for Hightouch API with Unity Catalog secrets integration.

    Authenticates via Bearer token loaded from:
    1. Unity Catalog Connection (conn_id) - production runtime
    2. UC secret scope "hightouch" key "api_key" via dbutils - Databricks notebooks
    3. Environment variable HIGHTOUCH_API_KEY - local development fallback

    Implements exponential backoff retry for transient errors:
    - 429 Too Many Requests (rate limit)
    - 5xx Server Errors

    Raises HightouchAPIError immediately on 4xx client errors (permanent failures).
    """

    BASE_URL = "https://api.hightouch.com"

    def __init__(
        self,
        api_key: Optional[str] = None,
        conn_id: Optional[str] = None,
        max_retries: int = 3,
        base_retry_delay: float = 2.0,
    ):
        """Initialize Hightouch API client.

        Args:
            api_key: Hightouch API key. If not provided, attempts to load from UC secrets or env var.
            conn_id: Unity Catalog Connection ID (for production runtime resolution).
            max_retries: Maximum number of retry attempts for transient errors (default: 3).
            base_retry_delay: Base delay in seconds for exponential backoff (default: 2.0).
        """
        self.conn_id = conn_id
        self.max_retries = max_retries
        self.base_retry_delay = base_retry_delay

        # Load API key from multiple sources (precedence: explicit > UC secrets > env var)
        if api_key:
            self.api_key = api_key
        else:
            self.api_key = self._load_api_key()

        if not self.api_key:
            raise HightouchAPIError(
                "Hightouch API key not found. Provide api_key parameter, "
                "set UC secret (hightouch.api_key), or set HIGHTOUCH_API_KEY env var."
            )

    def _load_api_key(self) -> Optional[str]:
        """Load API key from UC secrets or environment variable.

        Returns:
            API key string or None if not found.
        """
        # Try loading from Unity Catalog secrets via dbutils (Databricks notebooks)
        try:
            # In Databricks notebooks, dbutils is available in the global namespace
            import sys
            if 'dbutils' in dir():
                # dbutils is in local scope (unusual but possible)
                return eval('dbutils.secrets.get(scope="hightouch", key="api_key")')
        except Exception:
            pass

        # Try accessing via globals()
        try:
            import __main__
            if hasattr(__main__, '__builtins__'):
                builtins = __main__.__builtins__
                if isinstance(builtins, dict) and 'dbutils' in builtins:
                    return builtins['dbutils'].secrets.get(scope="hightouch", key="api_key")
        except Exception:
            pass

        # Try IPython approach (notebooks)
        try:
            from IPython import get_ipython
            ipython = get_ipython()
            if ipython and 'dbutils' in ipython.user_ns:
                return ipython.user_ns['dbutils'].secrets.get(scope="hightouch", key="api_key")
        except Exception:
            pass

        # Fallback to environment variable for local development
        return os.getenv("HIGHTOUCH_API_KEY")

    def _make_request(
        self,
        method: str,
        endpoint: str,
        json_data: Optional[Dict] = None,
        params: Optional[Dict] = None,
    ) -> Dict:
        """Make HTTP request to Hightouch API with retry logic.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path (e.g., "/api/v1/syncs/{sync_id}")
            json_data: JSON request body (optional)
            params: Query parameters (optional)

        Returns:
            Response JSON as dict

        Raises:
            HightouchAPIError: On API errors (4xx, 5xx after retries)
        """
        url = f"{self.BASE_URL}{endpoint}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(self.max_retries + 1):
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    json=json_data,
                    params=params,
                    timeout=30,
                )

                # Success - return response
                if response.status_code < 300:
                    return response.json()

                # 4xx Client Errors - raise immediately (permanent errors)
                if 400 <= response.status_code < 500 and response.status_code != 429:
                    raise HightouchAPIError(
                        f"Hightouch API client error: {response.status_code} - {response.text}",
                        status_code=response.status_code,
                        response_body=response.json() if response.text else None,
                    )

                # 429 Rate Limit or 5xx Server Error - retry with backoff
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < self.max_retries:
                        delay = self.base_retry_delay * (2**attempt)
                        time.sleep(delay)
                        continue
                    else:
                        # Max retries exceeded
                        raise HightouchAPIError(
                            f"Hightouch API error after {self.max_retries} retries: "
                            f"{response.status_code} - {response.text}",
                            status_code=response.status_code,
                            response_body=response.json() if response.text else None,
                        )

            except requests.exceptions.RequestException as e:
                if attempt < self.max_retries:
                    delay = self.base_retry_delay * (2**attempt)
                    time.sleep(delay)
                    continue
                else:
                    raise HightouchAPIError(f"Request failed after {self.max_retries} retries: {str(e)}")

        # Should not reach here, but just in case
        raise HightouchAPIError("Unexpected error in request retry loop")

    def get_sync(self, sync_id: str) -> Dict:
        """Get sync metadata.

        Args:
            sync_id: Hightouch sync ID

        Returns:
            Sync metadata dict including configuration and status

        Example:
            {
                "id": "123",
                "name": "My Sync",
                "status": "success",
                "schedule": {...},
                ...
            }
        """
        return self._make_request("GET", f"/api/v1/syncs/{sync_id}")

    def trigger_sync(self, sync_id: str, full_resync: bool = False) -> str:
        """Trigger a sync run.

        Args:
            sync_id: Hightouch sync ID
            full_resync: If True, performs a full resync instead of incremental (default: False)

        Returns:
            sync_request_id: Unique ID for this sync run (use for polling status)

        Example:
            sync_request_id = client.trigger_sync("123", full_resync=True)
        """
        payload = {"full_resync": full_resync} if full_resync else {}
        response = self._make_request("POST", f"/api/v1/syncs/{sync_id}/trigger", json_data=payload)
        return response["id"]  # sync_request_id

    def get_sync_request(self, sync_id: str, sync_request_id: str) -> Dict:
        """Get sync request status and metrics.

        Args:
            sync_id: Hightouch sync ID
            sync_request_id: Sync request ID from trigger_sync()

        Returns:
            Sync request details including status, counts, and error info

        Example:
            {
                "id": "req_123",
                "status": "success",
                "rows_added": 100,
                "rows_updated": 50,
                "rows_removed": 10,
                "error_rows": 2,
                "completion_ratio": 0.98,
                "error_message": null,
                ...
            }
        """
        # Query all runs for this sync (correct API endpoint)
        response = self._make_request("GET", f"/api/v1/syncs/{sync_id}/runs")
        runs = response.get('data', []) if isinstance(response, dict) else []

        # Find the specific run matching our sync_request_id
        for run in runs:
            if str(run.get('id')) == str(sync_request_id):
                # Map Hightouch API response to expected format
                return {
                    'id': run.get('id'),
                    'status': run.get('status'),
                    'rows_added': run.get('plannedRows', {}).get('addedCount', 0),
                    'rows_updated': run.get('plannedRows', {}).get('changedCount', 0),
                    'rows_removed': run.get('plannedRows', {}).get('removedCount', 0),
                    'error_rows': run.get('rejectedRows', 0),
                    'completion_ratio': run.get('completionRatio', 0),
                    'error_message': run.get('error'),
                    'started_at': run.get('startedAt'),
                    'finished_at': run.get('finishedAt')
                }

        # Run not found - may still be initializing
        raise HightouchAPIError(
            f"Sync request {sync_request_id} not found in runs for sync {sync_id}. "
            f"It may still be initializing."
        )

    def get_latest_sync_request(self, sync_id: str) -> Dict:
        """Get the most recent sync request for a sync.

        Args:
            sync_id: Hightouch sync ID

        Returns:
            Latest sync request details

        Example:
            latest = client.get_latest_sync_request("123")
        """
        response = self._make_request("GET", f"/api/v1/syncs/{sync_id}/sync_requests", params={"limit": 1})
        # API returns array, get first item
        if response and isinstance(response, list) and len(response) > 0:
            return response[0]
        elif response and isinstance(response, dict) and "data" in response:
            # Alternative API response format
            return response["data"][0] if response["data"] else {}
        return {}

    def list_syncs(self, limit: int = 100) -> list:
        """List all syncs in the workspace.

        Args:
            limit: Maximum number of syncs to return (default: 100)

        Returns:
            List of sync metadata dicts

        Example:
            syncs = client.list_syncs()
            for sync in syncs:
                print(f"{sync['id']}: {sync['name']}")
        """
        response = self._make_request("GET", "/api/v1/syncs", params={"limit": limit})
        # Handle different API response formats
        if isinstance(response, list):
            return response
        elif isinstance(response, dict) and "data" in response:
            return response["data"]
        return []

    def find_syncs_for_table(self, table_name: str) -> list:
        """Find all syncs configured for a specific Databricks table.

        Args:
            table_name: Fully qualified table name (e.g., "catalog.schema.table")

        Returns:
            List of sync IDs for syncs that use this table as source

        Example:
            sync_ids = client.find_syncs_for_table("hightouch.demo.customers")
            # Returns: ["12345", "67890"]
        """
        syncs = self.list_syncs()
        matching_sync_ids = []

        for sync in syncs:
            # Check if sync's model references this table
            # Model configuration is typically in sync['model'] or sync['source']
            model_config = sync.get("model", {})

            # Check various possible locations for table name
            model_name = model_config.get("name", "")
            model_query = model_config.get("query", "")
            model_table = model_config.get("table", "")

            # Match if table name appears in any configuration
            if (table_name.lower() in model_name.lower() or
                table_name.lower() in model_query.lower() or
                table_name.lower() in model_table.lower()):
                matching_sync_ids.append(sync["id"])

        return matching_sync_ids
