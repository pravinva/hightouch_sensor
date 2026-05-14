"""Hightouch Databricks Plugin - Native integration for Databricks Workflows."""

from .client import HightouchClient
from .sensor import HightouchSyncSensor
from .functions import (
    trigger_hightouch_sync,
    get_hightouch_sync_status,
    get_hightouch_sync_result,
)
from .exceptions import HightouchAPIError, HightouchSyncError

__version__ = "1.0.0"
__all__ = [
    "HightouchClient",
    "HightouchSyncSensor",
    "trigger_hightouch_sync",
    "get_hightouch_sync_status",
    "get_hightouch_sync_result",
    "HightouchAPIError",
    "HightouchSyncError",
]
