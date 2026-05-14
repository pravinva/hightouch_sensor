"""Comprehensive unit tests for Hightouch Databricks Plugin.

Tests cover:
- trigger_hightouch_sync: returns sync_request_id, full_resync parameter
- get_hightouch_sync_status: returns correct JSON structure
- get_hightouch_sync_result: returns correct JSON structure with error_rows
- HightouchSyncSensor.poll(): all status transitions
- Retry logic: 429 and 5xx retry with backoff, 4xx raises immediately
"""

import json
from unittest.mock import Mock, patch, MagicMock

import pytest

from hightouch_databricks_plugin import (
    HightouchClient,
    HightouchSyncSensor,
    trigger_hightouch_sync,
    get_hightouch_sync_status,
    get_hightouch_sync_result,
    HightouchAPIError,
    HightouchSyncError,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_client():
    """Mock HightouchClient for testing functions and sensor."""
    with patch("hightouch_databricks_plugin.functions.HightouchClient") as mock:
        yield mock


@pytest.fixture
def mock_requests():
    """Mock requests library for testing client retry logic."""
    with patch("hightouch_databricks_plugin.client.requests") as mock:
        yield mock


# =============================================================================
# Test trigger_hightouch_sync
# =============================================================================


def test_trigger_hightouch_sync_returns_sync_request_id(mock_client):
    """Test that trigger_hightouch_sync returns sync_request_id."""
    # Setup
    mock_instance = mock_client.return_value
    mock_instance.trigger_sync.return_value = "req_abc123"

    # Execute
    result = trigger_hightouch_sync(conn_id="hightouch", sync_id="sync_123")

    # Assert
    assert result == "req_abc123"
    mock_instance.trigger_sync.assert_called_once_with(sync_id="sync_123", full_resync=False)


def test_trigger_hightouch_sync_full_resync_true(mock_client):
    """Test that full_resync=True passes correct payload."""
    # Setup
    mock_instance = mock_client.return_value
    mock_instance.trigger_sync.return_value = "req_xyz789"

    # Execute
    result = trigger_hightouch_sync(conn_id="hightouch", sync_id="sync_456", full_resync=True)

    # Assert
    assert result == "req_xyz789"
    mock_instance.trigger_sync.assert_called_once_with(sync_id="sync_456", full_resync=True)


# =============================================================================
# Test get_hightouch_sync_status
# =============================================================================


def test_get_hightouch_sync_status_returns_correct_structure(mock_client):
    """Test that get_hightouch_sync_status returns correct JSON structure."""
    # Setup
    mock_instance = mock_client.return_value
    mock_instance.get_latest_sync_request.return_value = {
        "status": "success",
        "finished_at": "2024-01-15T10:30:00Z",
        "rows_added": 100,
        "rows_updated": 50,
        "rows_removed": 10,
        "error_message": None,
    }

    # Execute
    result_json = get_hightouch_sync_status(conn_id="hightouch", sync_id="sync_123")
    result = json.loads(result_json)

    # Assert
    assert result["status"] == "success"
    assert result["last_run_at"] == "2024-01-15T10:30:00Z"
    assert result["rows_added"] == 100
    assert result["rows_updated"] == 50
    assert result["rows_removed"] == 10
    assert result["error_message"] is None


# =============================================================================
# Test get_hightouch_sync_result
# =============================================================================


def test_get_hightouch_sync_result_returns_correct_structure(mock_client):
    """Test that get_hightouch_sync_result returns correct JSON with error_rows."""
    # Setup
    mock_instance = mock_client.return_value
    mock_instance.get_sync_request.return_value = {
        "status": "warning",
        "rows_added": 95,
        "rows_updated": 48,
        "rows_removed": 10,
        "error_rows": 5,
        "completion_ratio": 0.95,
        "error_message": "Some rows failed validation",
    }

    # Execute
    result_json = get_hightouch_sync_result(
        conn_id="hightouch", sync_id="sync_123", sync_request_id="req_abc"
    )
    result = json.loads(result_json)

    # Assert
    assert result["status"] == "warning"
    assert result["rows_added"] == 95
    assert result["rows_updated"] == 48
    assert result["rows_removed"] == 10
    assert result["error_rows"] == 5
    assert result["completion_ratio"] == 0.95
    assert result["error_message"] == "Some rows failed validation"


# =============================================================================
# Test HightouchSyncSensor.poll()
# =============================================================================


def test_sensor_poll_success_returns_true():
    """Test sensor returns True on success status."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(
        return_value={
            "status": "success",
            "rows_added": 100,
            "rows_updated": 50,
            "rows_removed": 10,
        }
    )

    # Execute
    result = sensor.poll()

    # Assert
    assert result is True


def test_sensor_poll_warning_returns_true_with_log(caplog):
    """Test sensor returns True on warning status and logs warning message."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(
        return_value={
            "status": "warning",
            "rows_added": 95,
            "rows_updated": 48,
            "error_rows": 5,
        }
    )

    # Execute
    with caplog.at_level("WARNING"):
        result = sensor.poll()

    # Assert
    assert result is True
    assert "WARNINGS" in caplog.text
    assert "errors=5" in caplog.text


def test_sensor_poll_queued_returns_false():
    """Test sensor returns False on queued status (defer execution)."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(return_value={"status": "queued", "completion_ratio": 0})

    # Execute
    result = sensor.poll()

    # Assert
    assert result is False


def test_sensor_poll_running_returns_false():
    """Test sensor returns False on running status (defer execution)."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(return_value={"status": "running", "completion_ratio": 0.45})

    # Execute
    result = sensor.poll()

    # Assert
    assert result is False


def test_sensor_poll_interrupted_returns_false():
    """Test sensor returns False on interrupted status (defer execution)."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(return_value={"status": "interrupted", "completion_ratio": 0.75})

    # Execute
    result = sensor.poll()

    # Assert
    assert result is False


def test_sensor_poll_failed_raises_hightouchsyncerror():
    """Test sensor raises HightouchSyncError on failed status."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(
        return_value={
            "status": "failed",
            "error_message": "Connection timeout to destination",
        }
    )

    # Execute & Assert
    with pytest.raises(HightouchSyncError) as exc_info:
        sensor.poll()

    assert "failed" in str(exc_info.value)
    assert "Connection timeout" in str(exc_info.value)


def test_sensor_poll_cancelled_raises_hightouchsyncerror():
    """Test sensor raises HightouchSyncError on cancelled status."""
    # Setup
    sensor = HightouchSyncSensor(
        conn_id="hightouch",
        sync_id="sync_123",
        sync_request_id="req_abc",
        api_key="test_key",
    )
    sensor.client.get_sync_request = Mock(return_value={"status": "cancelled"})

    # Execute & Assert
    with pytest.raises(HightouchSyncError) as exc_info:
        sensor.poll()

    assert "cancelled" in str(exc_info.value)


# =============================================================================
# Test Retry Logic
# =============================================================================


def test_client_429_retries_with_backoff(mock_requests):
    """Test that 429 status retries 3 times with exponential backoff, then raises."""
    # Setup
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.text = "Rate limit exceeded"
    mock_response.json.return_value = {"error": "too many requests"}
    mock_requests.request.return_value = mock_response

    client = HightouchClient(api_key="test_key")

    # Execute & Assert
    with pytest.raises(HightouchAPIError) as exc_info:
        client.get_sync("sync_123")

    # Should retry 3 times (total 4 calls: initial + 3 retries)
    assert mock_requests.request.call_count == 4
    assert "after 3 retries" in str(exc_info.value)


def test_client_5xx_retries_then_raises(mock_requests):
    """Test that 5xx server errors retry 3 times then raise."""
    # Setup
    mock_response = Mock()
    mock_response.status_code = 503
    mock_response.text = "Service unavailable"
    mock_response.json.return_value = {"error": "service down"}
    mock_requests.request.return_value = mock_response

    client = HightouchClient(api_key="test_key")

    # Execute & Assert
    with pytest.raises(HightouchAPIError) as exc_info:
        client.get_sync("sync_123")

    # Should retry 3 times (total 4 calls: initial + 3 retries)
    assert mock_requests.request.call_count == 4
    assert "after 3 retries" in str(exc_info.value)


def test_client_4xx_raises_immediately_without_retry(mock_requests):
    """Test that 4xx client errors raise immediately without retry."""
    # Setup
    mock_response = Mock()
    mock_response.status_code = 404
    mock_response.text = "Sync not found"
    mock_response.json.return_value = {"error": "not found"}
    mock_requests.request.return_value = mock_response

    client = HightouchClient(api_key="test_key")

    # Execute & Assert
    with pytest.raises(HightouchAPIError) as exc_info:
        client.get_sync("sync_123")

    # Should NOT retry - only 1 call
    assert mock_requests.request.call_count == 1
    assert "404" in str(exc_info.value)
    assert "client error" in str(exc_info.value)


def test_client_success_after_retry(mock_requests):
    """Test that client succeeds if retry attempt returns success."""
    # Setup - fail twice, succeed on third
    responses = [
        Mock(status_code=503, text="Unavailable"),  # First attempt
        Mock(status_code=503, text="Unavailable"),  # First retry
        Mock(status_code=200, json=lambda: {"id": "sync_123"}),  # Second retry - success
    ]
    mock_requests.request.side_effect = responses

    client = HightouchClient(api_key="test_key")

    # Execute
    result = client.get_sync("sync_123")

    # Assert
    assert result["id"] == "sync_123"
    assert mock_requests.request.call_count == 3


# =============================================================================
# Test API Key Loading
# =============================================================================


def test_client_loads_api_key_from_parameter():
    """Test client uses explicit api_key parameter."""
    client = HightouchClient(api_key="explicit_key")
    assert client.api_key == "explicit_key"


def test_client_loads_api_key_from_env_var():
    """Test client falls back to HIGHTOUCH_API_KEY env var."""
    with patch.dict("os.environ", {"HIGHTOUCH_API_KEY": "env_key"}):
        client = HightouchClient()
        assert client.api_key == "env_key"


def test_client_raises_if_no_api_key():
    """Test client raises error if no API key found."""
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(HightouchAPIError) as exc_info:
            HightouchClient()

        assert "API key not found" in str(exc_info.value)
