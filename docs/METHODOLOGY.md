# Methodology: Hightouch Databricks Plugin Design

This document explains the architectural decisions, extensibility patterns, and design philosophy behind the Hightouch Databricks Lakeflow plugin.

## Table of Contents

1. [API Surface Decisions](#api-surface-decisions)
2. [Extensibility Pattern for Reverse ETL Sensors](#extensibility-pattern-for-reverse-etl-sensors)
3. [Secret Management Strategy](#secret-management-strategy)
4. [Genie Code Skill Registration](#genie-code-skill-registration)
5. [Data Activation Pipeline Pattern](#data-activation-pipeline-pattern)
6. [Known Limitations](#known-limitations)

---

## API Surface Decisions

### Why `sync_request_id` instead of `sync_id` for polling?

**Problem**: The Hightouch API has two identifiers:
- `sync_id`: The configuration ID for a sync (e.g., "salesforce_opportunities")
- `sync_request_id`: A unique ID for each run of that sync

**Decision**: We use `sync_request_id` for polling, not `sync_id`.

**Reason**: When you query `/syncs/{sync_id}`, you get the **latest run state**. If a new sync run starts while the sensor is still polling, the API will return the new run's state, not the one you're monitoring. This can cause:
- False positives (sensor sees "success" from a different run)
- False negatives (sensor sees "queued" from a new run when the old one succeeded)
- Lost tracking of the original run

**Example of the problem**:
```python
# Time 0: Trigger sync
sync_request_id_1 = trigger_sync("sync_123")  # Returns "req_abc"

# Time 1: Sensor polls /syncs/sync_123
# Returns: {"status": "running", "id": "req_abc"}  ✅ Correct

# Time 2: Someone manually triggers sync_123 from Hightouch UI
# New sync_request_id_2 = "req_xyz" is created

# Time 3: Sensor polls /syncs/sync_123 again
# Returns: {"status": "queued", "id": "req_xyz"}  ❌ Wrong! This is a new run!
```

**Solution**: Always poll `/syncs/{sync_id}/sync_requests/{sync_request_id}` with the stable ID.

---

### Why is `warning` treated as success?

**Hightouch Sync States**:
- `queued`: Not started yet
- `running`: In progress
- `interrupted`: Paused (transient, will resume)
- `success`: All rows synced successfully
- `warning`: **Most rows synced, but some failed** (partial success)
- `failed`: Sync did not complete
- `cancelled`: User manually cancelled

**Decision**: The sensor returns `True` for both `success` and `warning`.

**Reason**: Hightouch uses `warning` for **partial syncs** where:
- 95% of rows synced successfully, 5% failed validation
- The sync **completed its execution** but encountered row-level errors
- This is **not a pipeline blocker** — the data activation happened

**Alternative considered**: Treating `warning` as a failure would cause pipelines to fail for minor row-level issues (e.g., 1 out of 10,000 rows had invalid email format). This is too strict for most use cases.

**How it's surfaced**:
```python
if status == "warning":
    logger.warning(
        f"Hightouch sync {self.sync_id} completed with WARNINGS "
        f"(added={rows_added}, updated={rows_updated}, errors={error_rows})"
    )
    return True  # Still returns True, but warning is logged
```

Users can inspect `error_rows` and `completion_ratio` in the result if they need to enforce stricter thresholds.

---

### What was excluded from the API surface and why?

This plugin focuses on **orchestration**, not **administration**. The following Hightouch API endpoints were intentionally excluded:

#### Excluded: Sync Creation/Deletion
```python
# Not implemented:
def create_sync(source_id, destination_id, mappings): ...
def delete_sync(sync_id): ...
```

**Reason**: These are **admin operations** performed infrequently via the Hightouch UI. Databricks Workflows are for **runtime orchestration**, not infrastructure provisioning. Including these would:
- Blur the line between Terraform/IaC and workflow orchestration
- Add complexity for a use case that's already well-served by the Hightouch UI

**Analogy**: Databricks Workflows don't create Delta tables — they process data in existing tables. Similarly, this plugin triggers syncs in existing Hightouch configurations.

#### Excluded: Schema Management
```python
# Not implemented:
def update_column_mappings(sync_id, mappings): ...
def infer_schema(sync_id): ...
```

**Reason**: Schema changes are **admin operations** that should be tested and reviewed, not automated in production workflows.

#### Excluded: Audience Management
```python
# Not implemented:
def create_audience(model_id, filters): ...
```

**Reason**: Hightouch Audiences are a separate product for user segmentation. This plugin focuses on **Reverse ETL** (syncing data warehouse rows to SaaS apps), not audience building.

---

## Extensibility Pattern for Reverse ETL Sensors

This plugin establishes a reusable pattern for **any reverse ETL platform** that follows a trigger-poll-result workflow.

### Reverse ETL APIs Share a Common Pattern

**Census, Hightouch, and Polytomic** all use the same orchestration flow:

1. **Trigger sync** → Returns `run_id` (or `sync_request_id`)
2. **Poll run status** → Returns `queued | running | success | failed`
3. **Get result** → Returns `rows_added`, `rows_updated`, `error_rows`

### Abstract Base Class for Reverse ETL Sensors

```python
from abc import ABC, abstractmethod
from typing import Dict

class ReverseETLSensor(ABC):
    """Abstract base class for reverse ETL platform sensors.

    Subclasses: HightouchSyncSensor, CensusSyncSensor, PolytomicSyncSensor
    """

    def __init__(
        self,
        conn_id: str,
        sync_id: str,
        run_id: str,  # Generic term (sync_request_id in Hightouch, run_id in Census)
        api_key: str = None,
    ):
        self.conn_id = conn_id
        self.sync_id = sync_id
        self.run_id = run_id
        self.client = self._create_client(api_key=api_key, conn_id=conn_id)

    @abstractmethod
    def _create_client(self, api_key: str, conn_id: str):
        """Create platform-specific API client (e.g., CensusClient)."""
        pass

    @abstractmethod
    def poll(self) -> bool:
        """Poll sync status.

        Returns:
            True: Terminal success state (sync completed)
            False: Non-terminal state (queued/running, defer execution)

        Raises:
            SyncError: Terminal failure state (failed/cancelled)
        """
        pass
```

### Example: Census Sync Sensor

```python
class CensusSyncSensor(ReverseETLSensor):
    """Sensor for Census reverse ETL syncs."""

    def _create_client(self, api_key: str, conn_id: str):
        from census_databricks_plugin import CensusClient
        return CensusClient(api_key=api_key, conn_id=conn_id)

    def poll(self) -> bool:
        """Poll Census sync run status."""
        sync_run = self.client.get_sync_run(
            sync_id=self.sync_id,
            run_id=self.run_id
        )

        status = sync_run.get("status", "unknown").lower()

        # Census status mapping (same as Hightouch)
        if status == "completed":
            return True
        elif status in ["pending", "working"]:
            return False  # Defer
        elif status in ["failed", "cancelled"]:
            raise CensusSyncError(f"Census sync {status}: {sync_run.get('error_message')}")
        else:
            raise CensusSyncError(f"Unknown status: {status}")
```

### What changes between platforms?

| Aspect | Hightouch | Census | Polytomic |
|--------|-----------|---------|-----------|
| **Base URL** | `api.hightouch.com` | `app.getcensus.com/api` | `app.polytomic.com/api` |
| **Trigger endpoint** | `POST /syncs/{id}/trigger` | `POST /syncs/{id}/trigger` | `POST /syncs/{id}/execute` |
| **Run ID field** | `sync_request_id` | `run_id` | `execution_id` |
| **Success status** | `success` | `completed` | `succeeded` |
| **In-progress status** | `running` | `working` | `running` |

**Key insight**: The state machine is identical. Only the naming differs.

---

## Secret Management Strategy

### Production: Unity Catalog Secrets (Recommended)

**Why**: Unity Catalog provides:
- Centralized secret management across workspaces
- Fine-grained access control (who can read which secrets)
- Audit logging (who accessed which secret when)
- No plaintext secrets in code

**Setup**:
```python
# Create secret scope
databricks secrets create-scope hightouch

# Store API key
databricks secrets put-secret hightouch api_key
# Paste API key when prompted: 7d150353-f4cf-4254-b8bb-1ad4b8d14ee3

# Usage in workflow
trigger_hightouch_sync(
    conn_id="hightouch",  # Maps to secret scope name
    sync_id="salesforce_opportunities"
    # No api_key parameter - loaded from UC automatically
)
```

**How it works**:
```python
class HightouchClient:
    def __init__(self, api_key: str = None, conn_id: str = None):
        if api_key:
            self.api_key = api_key
        elif conn_id:
            try:
                # Try Unity Catalog secrets first
                from dbutils import DBUtils
                dbutils = DBUtils()
                self.api_key = dbutils.secrets.get(scope=conn_id, key="api_key")
            except Exception:
                # Fall back to env var (for local dev)
                self.api_key = os.getenv("HIGHTOUCH_API_KEY")
```

### Local Development: Environment Variable

**Why**: Unity Catalog secrets are only accessible in Databricks. For local pytest runs and Jupyter notebooks, use environment variables.

**Setup**:
```bash
export HIGHTOUCH_API_KEY="7d150353-f4cf-4254-b8bb-1ad4b8d14ee3"
pytest tests/
```

**In code**:
```python
# Local notebook
client = HightouchClient()  # Reads from HIGHTOUCH_API_KEY env var
```

### Priority Order

1. Explicit `api_key` parameter (for testing)
2. Unity Catalog secrets via `conn_id` (for production)
3. `HIGHTOUCH_API_KEY` environment variable (for local dev)
4. Raise error if none found

---

## Genie Code Skill Registration

### What is Genie Code?

Databricks Genie Code allows users to trigger workflows via **natural language** (e.g., "Sync my Salesforce opportunities"). To enable this, register the plugin functions as Genie Code skills.

### Registration Example

```python
# In Databricks notebook or job
from hightouch_databricks_plugin import trigger_hightouch_sync

# Register function as Genie skill
dbutils.genie.register_function(
    function=trigger_hightouch_sync,
    name="sync_hightouch_data",
    description="Trigger a Hightouch reverse ETL sync to push warehouse data to a SaaS application",
    examples=[
        {
            "input": "Sync Salesforce opportunities",
            "output": "trigger_hightouch_sync(conn_id='hightouch', sync_id='salesforce_opportunities')"
        },
        {
            "input": "Push updated customer records to HubSpot",
            "output": "trigger_hightouch_sync(conn_id='hightouch', sync_id='hubspot_contacts')"
        },
        {
            "input": "Full resync of Marketo leads",
            "output": "trigger_hightouch_sync(conn_id='hightouch', sync_id='marketo_leads', full_resync=True)"
        }
    ]
)
```

### Natural Language Invocation

Once registered, users can ask Genie:

**User**: "Can you sync my Salesforce opportunities?"

**Genie**: "I'll trigger the Hightouch sync for Salesforce opportunities."
```python
trigger_hightouch_sync(conn_id='hightouch', sync_id='salesforce_opportunities')
# Returns: "req_abc123"
```

**User**: "What's the status of that sync?"

**Genie**: "Let me check the Hightouch sync status."
```python
get_hightouch_sync_status(conn_id='hightouch', sync_id='salesforce_opportunities')
# Returns: {"status": "success", "rows_added": 1234, ...}
```

### Why This Matters

- **Non-technical users** (data analysts, RevOps) can trigger reverse ETL syncs without learning YAML
- **Self-service data activation** without waiting for data engineers
- **Auditability**: Genie logs all natural language requests and their function calls

---

## Data Activation Pipeline Pattern

### The Traditional Problem: Separate Orchestration Planes

**Before Databricks Workflows**:
```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Airflow   │────▶│ Databricks  │────▶│  Airflow    │────▶│  Hightouch  │
│   (ingest)  │     │    (DLT)    │     │   (poll)    │     │   (sync)    │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
```

**Problems**:
- **Three orchestration systems**: Airflow (ingest), Databricks (transform), Airflow again (activate)
- **Context switches**: Jump between UIs to debug failures
- **Polling waste**: Airflow holds worker slots while waiting for Hightouch
- **No formal dependencies**: If Databricks transform fails, Hightouch still runs (stale data)

### The Solution: Unified Data Activation Pipeline

**With Databricks Workflows + Hightouch Sensor**:
```
┌────────────────────────────────────────────────────────────────────┐
│                  Databricks Workflow (Single Plane)                │
│                                                                     │
│  AirflowSensor ──▶ DLT Pipeline ──▶ trigger_hightouch_sync        │
│  (wait for       │ (transform)    │ (activate)                     │
│   upstream)      │                │                                │
│                  │                ▼                                 │
│                  │         HightouchSyncSensor                      │
│                  │         (deferrable wait)                        │
└────────────────────────────────────────────────────────────────────┘
```

**Benefits**:
1. **Single orchestration plane**: All tasks in Databricks Workflows UI
2. **Formal dependencies**: Hightouch only runs if DLT succeeds
3. **Deferrable compute**: Sensor releases cluster during Hightouch sync (~99% cost reduction)
4. **End-to-end observability**: One lineage graph from raw data → activated data
5. **Failure propagation**: If any stage fails, downstream stages don't run (data consistency)

### Why This is Architecturally Significant

**Data Activation is the final mile**: It's not enough to transform data in a warehouse. The value is realized when that data **flows into operational systems** (Salesforce, HubSpot, Marketo) where business users act on it.

**Before**: Data teams managed transform pipelines, but had no visibility into activation.

**After**: Data teams own the entire flow from raw data → curated tables → activated in SaaS apps. One workflow, one SLA, one failure notification.

---

## Known Limitations

### 1. Hightouch Free Tier Rate Limits

**Limit**: Free tier allows ~10 API calls per minute.

**Impact**: If you have a workflow polling every 10 seconds, you'll hit the rate limit in ~2 minutes.

**Mitigation**:
```yaml
sensor_task:
  python_sensor:
    python_class: HightouchSyncSensor
    parameters:
      conn_id: "hightouch"
      sync_id: "salesforce_opportunities"
  polling_interval: 60s  # ⚠️ Use 60s on free tier, not 10s
```

**Recommendation**: Use 60-second polling on free tier, 30-second on paid plans.

---

### 2. Warning State Ambiguity

**Problem**: Hightouch returns `warning` status for two scenarios:
1. **Partial success**: 95% of rows synced, 5% failed validation (acceptable)
2. **Degraded destination**: Destination API is slow, but sync completed (acceptable)

There's no distinction in the API response.

**Mitigation**: Inspect `error_rows` and `completion_ratio` in the result:
```python
result = json.loads(get_hightouch_sync_result(
    conn_id="hightouch",
    sync_id="salesforce_opportunities",
    sync_request_id="req_abc"
))

if result["completion_ratio"] < 0.90:
    raise Exception(f"Too many errors: {result['error_rows']} rows failed")
```

---

### 3. Task Values Requirement

**Problem**: The sensor needs `sync_request_id` from the trigger task. This must be passed via **Databricks task values**.

**Incorrect** (won't work):
```yaml
tasks:
  - task_key: trigger_sync
    python_task:
      python_function: trigger_hightouch_sync

  - task_key: wait_for_sync
    sensor_task:
      python_sensor:
        python_class: HightouchSyncSensor
        parameters:
          sync_request_id: "???"  # ❌ How do we get this?
```

**Correct** (uses task values):
```yaml
tasks:
  - task_key: trigger_sync
    python_task:
      python_function: trigger_hightouch_sync
    # Function returns sync_request_id as string

  - task_key: wait_for_sync
    depends_on:
      - task_key: trigger_sync
    sensor_task:
      python_sensor:
        python_class: HightouchSyncSensor
        parameters:
          sync_request_id: "{{tasks.trigger_sync.values.sync_request_id}}"
          # ✅ References return value from trigger task
```

**Why this matters**: Databricks task values only support **string or JSON** return types. The trigger function returns a plain string (the `sync_request_id`), which is automatically captured.

---

## Summary

This plugin establishes a **production-grade pattern** for integrating reverse ETL platforms into Databricks Workflows:

1. **API design**: Focused on orchestration (trigger, poll, result), not administration
2. **Extensibility**: Abstract base class makes it trivial to add Census, Polytomic, etc.
3. **Security**: UC secrets for production, env vars for local dev
4. **Usability**: Genie Code skills enable natural language activation
5. **Architecture**: Enables end-to-end data activation pipelines with formal dependencies and deferrable compute

For implementation details, see:
- [README.md](../README.md) - Quick start and API reference
- [MIGRATION_GUIDE.md](./MIGRATION_GUIDE.md) - Migration from Airflow to Databricks Workflows
