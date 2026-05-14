# Migration Guide: Adopting Databricks Workflows with Hightouch Sensor

This guide covers two common migration scenarios for teams moving to Databricks Workflows with native Hightouch integration.

## Table of Contents

1. [Scenario 1: DIY Notebook Polling → Databricks Workflows](#scenario-1-diy-notebook-polling--databricks-workflows)
2. [Scenario 2: Airflow + Hightouch → Databricks Workflows Unified Pipeline](#scenario-2-airflow--hightouch--databricks-workflows-unified-pipeline)
3. [Migration Mapping Reference](#migration-mapping-reference)

---

## Scenario 1: DIY Notebook Polling → Databricks Workflows

### Before: Polling Loop in Databricks Notebook

Many teams start with a Databricks notebook that calls the Hightouch API in a while loop with `time.sleep()`, polling sync status until complete. This pattern holds compute resources (and costs) throughout the wait period.

**Current Implementation (`hightouch_poll_notebook.py`):**

```python
# Cell 1: Trigger sync
import requests
import time

API_KEY = dbutils.secrets.get("hightouch", "api_key")
SYNC_ID = "123456"

headers = {"Authorization": f"Bearer {API_KEY}"}

# Trigger sync
response = requests.post(
    f"https://api.hightouch.com/api/v1/syncs/{SYNC_ID}/trigger",
    headers=headers
)
sync_request_id = response.json()["id"]
print(f"Triggered sync request: {sync_request_id}")

# Cell 2: Poll until complete
while True:
    response = requests.get(
        f"https://api.hightouch.com/api/v1/syncs/{SYNC_ID}/sync_requests/{sync_request_id}",
        headers=headers
    )
    status = response.json()["status"]

    print(f"Status: {status}")

    if status == "success":
        print("Sync completed successfully!")
        break
    elif status == "failed":
        raise Exception("Sync failed!")
    elif status in ["queued", "running"]:
        time.sleep(30)  # Wait 30 seconds, HOLDING COMPUTE
    else:
        raise Exception(f"Unexpected status: {status}")

# Cell 3: Get results
response = requests.get(
    f"https://api.hightouch.com/api/v1/syncs/{SYNC_ID}/sync_requests/{sync_request_id}",
    headers=headers
)
result = response.json()
print(f"Rows added: {result['rows_added']}")
print(f"Rows updated: {result['rows_updated']}")
```

**Problems with this approach:**
- **Compute waste**: Cluster runs continuously during 5-15 minute sync wait
- **Cost**: ~$0.40/hour DBU cost during wait (est. $0.04-0.10 per sync)
- **No retry logic**: Network failures require manual intervention
- **Hard to orchestrate**: Difficult to chain with other tasks
- **No observability**: Status tracking only via notebook output

---

### After: Databricks Workflow with Sensor

**New Implementation (`databricks.yml`):**

```yaml
resources:
  jobs:
    hightouch_sync_workflow:
      name: "Hightouch Sync - Deferrable"

      tasks:
        # Task 1: Trigger sync
        - task_key: trigger_sync
          python_task:
            python_function: trigger_hightouch_sync
            parameters:
              conn_id: "hightouch"
              sync_id: "123456"
              full_resync: false
          libraries:
            - pypi:
                package: hightouch-databricks-plugin

        # Task 2: Wait for completion (DEFERRABLE - releases compute)
        - task_key: wait_for_sync
          depends_on:
            - task_key: trigger_sync
          sensor_task:
            python_sensor:
              python_class: HightouchSyncSensor
              parameters:
                conn_id: "hightouch"
                sync_id: "123456"
                sync_request_id: "{{tasks.trigger_sync.values.sync_request_id}}"
            polling_interval: 30s
          libraries:
            - pypi:
                package: hightouch-databricks-plugin

        # Task 3: Get results
        - task_key: get_results
          depends_on:
            - task_key: wait_for_sync
          python_task:
            python_function: get_hightouch_sync_result
            parameters:
              conn_id: "hightouch"
              sync_id: "123456"
              sync_request_id: "{{tasks.trigger_sync.values.sync_request_id}}"
          libraries:
            - pypi:
                package: hightouch-databricks-plugin
```

**Benefits:**
- **Deferrable execution**: Sensor releases compute during wait (~99% cost reduction)
- **Cost**: ~$0.001/sync (only pay for trigger/check API calls)
- **Built-in retry**: Automatic retry on transient failures (429, 5xx)
- **Orchestration**: Easy to chain with upstream/downstream tasks
- **Observability**: Full Databricks Jobs UI visibility and monitoring

---

### Side-by-Side Comparison

| Aspect | DIY Polling Notebook | Databricks Workflow + Sensor |
|--------|---------------------|------------------------------|
| **Compute during wait** | Held (expensive) | Released (deferrable) |
| **Cost per sync** | ~$0.04-0.10 | ~$0.001 |
| **Retry logic** | Manual | Automatic (429, 5xx) |
| **Error handling** | try/except | Sensor raises on terminal states |
| **Task chaining** | Difficult | Native workflow dependencies |
| **Monitoring** | Notebook output | Databricks Jobs UI + metrics |
| **Code complexity** | ~50 lines | ~15 lines YAML |

---

## Scenario 2: Airflow + Hightouch → Databricks Workflows Unified Pipeline

### Before: Airflow Polling with Compute Waste

Many teams use Airflow to orchestrate their data pipelines, including Hightouch reverse ETL. Airflow polls Hightouch API in a loop, holding worker slots during the wait.

**Current Architecture:**

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│     Airflow     │────▶│   Databricks    │────▶│     Airflow     │
│  (trigger DLT)  │     │   (transform)   │     │ (poll Hightouch)│
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

**Current Airflow DAG (`hightouch_sync_dag.py`):**

```python
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.sensors.python import PythonSensor
import requests
import time

def trigger_hightouch_sync(**context):
    """Trigger Hightouch sync via API."""
    response = requests.post(
        f"https://api.hightouch.com/api/v1/syncs/{SYNC_ID}/trigger",
        headers={"Authorization": f"Bearer {API_KEY}"}
    )
    sync_request_id = response.json()["id"]
    context['task_instance'].xcom_push(key='sync_request_id', value=sync_request_id)
    return sync_request_id

def poll_hightouch_sync(**context):
    """Poll Hightouch sync status - HOLDS AIRFLOW WORKER."""
    sync_request_id = context['task_instance'].xcom_pull(key='sync_request_id')

    while True:
        response = requests.get(
            f"https://api.hightouch.com/api/v1/syncs/{SYNC_ID}/sync_requests/{sync_request_id}",
            headers={"Authorization": f"Bearer {API_KEY}"}
        )
        status = response.json()["status"]

        if status == "success":
            return True
        elif status == "failed":
            raise Exception("Sync failed")
        elif status in ["queued", "running"]:
            time.sleep(60)  # ⚠️ HOLDS WORKER SLOT FOR 5-15 MINUTES
        else:
            raise Exception(f"Unexpected status: {status}")

with DAG('data_activation_pipeline', schedule_interval='@daily') as dag:

    run_dlt = DatabricksRunNowOperator(
        task_id='run_dlt_pipeline',
        job_id=123456
    )

    trigger_sync = PythonOperator(
        task_id='trigger_hightouch_sync',
        python_callable=trigger_hightouch_sync
    )

    wait_for_sync = PythonSensor(
        task_id='wait_for_hightouch_sync',
        python_callable=poll_hightouch_sync,
        mode='poke',  # ⚠️ Blocks worker slot
        poke_interval=60,
        timeout=3600
    )

    run_dlt >> trigger_sync >> wait_for_sync
```

**Problems:**
- **Airflow worker waste**: Worker slot held for 5-15 minutes during Hightouch sync
- **Context switching**: Jump between Airflow UI and Databricks UI
- **Separate orchestrators**: Airflow for activation, Databricks for transformation
- **XCom dependency**: Must pass `sync_request_id` via XCom (Airflow-specific pattern)
- **No deferrable execution**: Airflow 2.2+ has deferrables, but requires custom sensor implementation

---

### After: Databricks Workflows with Deferrable Sensor

**New Architecture:**

```
┌──────────────────────────────────────────────────────────────────┐
│              Databricks Workflow (Single Orchestration)          │
│                                                                   │
│  DLT Pipeline ──▶ trigger_hightouch_sync ──▶ HightouchSyncSensor│
│  (transform)      (activate)                  (deferrable wait)  │
└──────────────────────────────────────────────────────────────────┘
```

**New Implementation (`databricks.yml`):**

```yaml
resources:
  jobs:
    data_activation_pipeline:
      name: "Data Activation: Transform → Activate"

      schedule:
        quartz_cron_expression: "0 2 * * *"  # Daily at 2 AM
        timezone_id: "America/New_York"

      tasks:
        # Stage 1: Run DLT transformation pipeline
        - task_key: transform_data
          pipeline_task:
            pipeline_id: "customer_360_pipeline"

        # Stage 2: Trigger Hightouch reverse ETL
        - task_key: trigger_hightouch_sync
          depends_on:
            - task_key: transform_data
          python_task:
            python_function: trigger_hightouch_sync
            parameters:
              conn_id: "hightouch"
              sync_id: "salesforce_opportunities"
          libraries:
            - pypi:
                package: hightouch-databricks-plugin

        # Stage 3: Wait for Hightouch sync completion (DEFERRABLE)
        - task_key: wait_for_hightouch_sync
          depends_on:
            - task_key: trigger_hightouch_sync
          sensor_task:
            python_sensor:
              python_class: HightouchSyncSensor
              parameters:
                conn_id: "hightouch"
                sync_id: "salesforce_opportunities"
                sync_request_id: "{{tasks.trigger_hightouch_sync.values.sync_request_id}}"
            polling_interval: 30s
          libraries:
            - pypi:
                package: hightouch-databricks-plugin

        # Stage 4: Send completion notification
        - task_key: notify_completion
          depends_on:
            - task_key: wait_for_hightouch_sync
          notebook_task:
            notebook_path: /Workspace/Shared/notifications/send_slack_message
            base_parameters:
              message: "Data activation pipeline completed successfully"
```

**Benefits:**
- **Eliminate Airflow**: Consolidate orchestration in Databricks Workflows
- **Deferrable execution**: Sensor releases compute during Hightouch sync (~99% cost reduction vs Airflow)
- **Single UI**: All tasks visible in Databricks Workflows (no context switching)
- **Native task values**: Pass `sync_request_id` without XCom
- **Formal dependencies**: Activation only runs if transformation succeeds
- **Better observability**: End-to-end lineage from Delta tables to SaaS apps

---

### Cost Comparison: Before vs. After

**Before (Airflow + Databricks):**
- Airflow infrastructure: $200/month (EC2, RDS)
- Airflow worker slots: 5-15 min hold per sync × 10 syncs/day × 30 days = 25-75 hours/month
- Estimated worker cost: ~$100-300/month
- Hightouch sync: $1,200/month
- Databricks DLT: $300/month
- **Total**: $1,800-2,000/month

**After (Databricks Workflows Only):**
- Airflow infrastructure: $0 (eliminated)
- Databricks DLT + Workflows: $300/month
- Deferrable sensor cost: ~$0.001/sync (negligible)
- Hightouch sync: $1,200/month
- Plugin cost: $0 (open source)
- **Total**: $1,500/month

**Savings**: $300-500/month (~20-25% reduction) + simplified operations

---

## Migration Mapping Reference

### Concept Mapping

| Old Pattern | New Pattern | Benefit |
|-------------|-------------|---------|
| `while True: ... time.sleep()` | `sensor_task` | Deferrable execution |
| `time.sleep(30)` | `polling_interval: 30s` | Explicit configuration |
| Manual `job_id` tracking | Task values (`{{tasks.trigger.values.sync_request_id}}`) | Automatic propagation |
| Notebook cell output | Databricks Jobs UI logs | Professional monitoring |
| try/except for retries | Built-in retry (429, 5xx) | Robust error handling |
| Fixed schedule buffer | Task dependencies (`depends_on`) | Just-in-time execution |

### Code Complexity Reduction

| Metric | DIY Notebook | Databricks Workflow |
|--------|--------------|---------------------|
| Lines of code | ~50 (Python) | ~15 (YAML) |
| Error handling | ~10 lines | 0 (built-in) |
| Retry logic | ~15 lines | 0 (built-in) |
| **Total reduction** | - | **70% less code** |

---

## Next Steps

1. **Install plugin**: `pip install hightouch-databricks-plugin`
2. **Set up UC secrets**: Store Hightouch API key in Unity Catalog
3. **Test workflow**: Start with a simple trigger → sensor → result flow
4. **Migrate production**: Replace polling notebooks one at a time
5. **Optimize costs**: Monitor deferrable execution savings in Databricks Jobs UI

For detailed implementation examples, see:
- [METHODOLOGY.md](./METHODOLOGY.md) - Design decisions and extensibility patterns
- [README.md](../README.md) - Quick start and API reference
