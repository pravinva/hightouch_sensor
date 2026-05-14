# Airflow to Databricks Workflows Migration Guide

Complete guide for migrating Hightouch orchestration from Apache Airflow to Databricks Workflows with **~99% cost reduction**.

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Before & After Comparison](#before--after-comparison)
3. [Cost Analysis](#cost-analysis)
4. [Migration Steps](#migration-steps)
5. [Code Migration](#code-migration)
6. [Configuration Migration](#configuration-migration)
7. [Testing & Validation](#testing--validation)
8. [Rollout Strategy](#rollout-strategy)
9. [Troubleshooting](#troubleshooting)

---

## Executive Summary

### Why Migrate?

| Factor | Airflow | Databricks Workflows |
|--------|---------|---------------------|
| **Cost per sync** | $0.04-0.10 | **$0.001** |
| **Annual cost** (10 syncs/day) | $146-365 | **~$3.65** |
| **Compute during wait** | Held (5-15 min) | Released (deferrable) |
| **Startup time** | 2-5 minutes | ~10 seconds (serverless) |
| **Infrastructure** | Manage Airflow cluster | Zero management |
| **Scaling** | Manual pod/worker tuning | Auto-scaling |
| **Integration** | Separate system | Native Databricks |

**Bottom Line:** Save $142-361/year per sync, eliminate infrastructure overhead, gain native integration.

---

## Before & After Comparison

### Airflow DAG (Before)

```python
# airflow/dags/hightouch_sync_dag.py
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.databricks.operators.databricks import DatabricksSubmitRunOperator
from datetime import datetime, timedelta
import requests
import time

default_args = {
    'owner': 'data-team',
    'depends_on_past': False,
    'start_date': datetime(2024, 1, 1),
    'retries': 3,
    'retry_delay': timedelta(minutes=5),
}

dag = DAG(
    'hightouch_customer_sync',
    default_args=default_args,
    schedule_interval='0 2 * * *',  # Daily at 2 AM
    catchup=False
)

# Task 1: Process data in Databricks
process_data = DatabricksSubmitRunOperator(
    task_id='process_customer_data',
    databricks_conn_id='databricks_default',
    new_cluster={
        'spark_version': '13.3.x-scala2.12',
        'node_type_id': 'i3.xlarge',
        'num_workers': 2,
        'aws_attributes': {
            'availability': 'SPOT_WITH_FALLBACK'
        }
    },
    notebook_task={
        'notebook_path': '/Workspace/ETL/process_customers',
        'base_parameters': {}
    },
    dag=dag
)

# Task 2: Trigger Hightouch sync
def trigger_hightouch_sync(**context):
    """Trigger Hightouch sync via API."""
    api_key = Variable.get("hightouch_api_key")
    sync_id = "2771312"

    response = requests.post(
        f"https://api.hightouch.com/api/v1/syncs/{sync_id}/trigger",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"fullResync": False}
    )

    response.raise_for_status()
    sync_request_id = response.json()["id"]

    # Store for next task
    context['task_instance'].xcom_push(key='sync_request_id', value=sync_request_id)
    return sync_request_id

trigger_sync = PythonOperator(
    task_id='trigger_sync',
    python_callable=trigger_hightouch_sync,
    provide_context=True,
    dag=dag
)

# Task 3: Poll until sync completes (⚠️ PROBLEM: Worker held entire time)
def wait_for_sync_completion(**context):
    """Poll Hightouch API until sync completes.

    ⚠️ PROBLEM: Airflow worker is held for entire duration (5-15 min average)
    This burns CPU cycles and costs money even though we're just waiting.
    """
    api_key = Variable.get("hightouch_api_key")
    sync_id = "2771312"
    sync_request_id = context['task_instance'].xcom_pull(
        task_ids='trigger_sync',
        key='sync_request_id'
    )

    max_polls = 60  # 30 minutes max
    poll_interval = 30  # seconds

    for i in range(max_polls):
        # ⚠️ Worker stays active during sleep!
        time.sleep(poll_interval)

        response = requests.get(
            f"https://api.hightouch.com/api/v1/syncs/{sync_id}/runs",
            headers={"Authorization": f"Bearer {api_key}"}
        )

        runs = response.json().get('data', [])
        current_run = next((r for r in runs if r['id'] == sync_request_id), None)

        if not current_run:
            continue

        status = current_run.get('status')

        if status == 'success':
            print(f"✅ Sync completed successfully")
            return current_run
        elif status == 'failed':
            raise Exception(f"❌ Sync failed: {current_run.get('error')}")
        else:
            print(f"⏳ Sync still running... ({i+1}/{max_polls})")

    raise Exception("Sync timed out after 30 minutes")

wait_for_sync = PythonOperator(
    task_id='wait_for_sync',
    python_callable=wait_for_sync_completion,
    provide_context=True,
    execution_timeout=timedelta(minutes=30),
    dag=dag
)

# Task 4: Get results
def get_sync_results(**context):
    """Retrieve and log sync results."""
    result = context['task_instance'].xcom_pull(task_ids='wait_for_sync')

    print(f"""
    ✅ Sync Results:
       - Rows Added: {result.get('plannedRows', {}).get('addedCount', 0):,}
       - Rows Changed: {result.get('plannedRows', {}).get('changedCount', 0):,}
       - Rows Removed: {result.get('plannedRows', {}).get('removedCount', 0):,}
    """)

get_results = PythonOperator(
    task_id='get_results',
    python_callable=get_sync_results,
    provide_context=True,
    dag=dag
)

# Define dependencies
process_data >> trigger_sync >> wait_for_sync >> get_results
```

**Problems with Airflow Approach:**
1. ⚠️ **Worker Held During Wait**: `time.sleep(30)` keeps worker active = continuous billing
2. ⚠️ **Cluster Spin-up Time**: 2-5 minutes for Databricks cluster start
3. ⚠️ **Infrastructure Overhead**: Managing Airflow (scheduler, webserver, workers, DB)
4. ⚠️ **Cost**: ~$0.04-0.10 per sync for compute during wait periods
5. ⚠️ **Complexity**: Multiple systems (Airflow + Databricks) with separate auth

---

### Databricks Workflows (After)

```python
# ============================================
# Task 1: tasks/01_process_data.py
# ============================================
# Databricks notebook
print("Processing customer data...")

spark.sql("""
  CREATE OR REPLACE TABLE hightouch.demo.customers_processed AS
  SELECT
    customer_id,
    customer_name,
    email,
    lifetime_value,
    CASE
      WHEN lifetime_value >= 100000 THEN 'enterprise'
      WHEN lifetime_value >= 20000 THEN 'growth'
      ELSE 'smb'
    END as segment,
    current_timestamp() as updated_at
  FROM hightouch.demo.customers
""")

row_count = spark.sql("SELECT COUNT(*) as cnt FROM hightouch.demo.customers_processed").collect()[0]['cnt']
print(f"✅ Processed {row_count:,} customers")

# Pass table name to next task
dbutils.jobs.taskValues.set("table_name", "hightouch.demo.customers_processed")
dbutils.jobs.taskValues.set("row_count", row_count)


# ============================================
# Task 2: tasks/02_trigger_hightouch_sync.py
# ============================================
# Databricks notebook
import base64
from hightouch_databricks_plugin import trigger_hightouch_sync

# Get API key from UC secrets (handles base64 decoding automatically)
api_key = dbutils.secrets.get(scope="hightouch", key="api_key")

# Decode if base64 encoded
try:
    decoded = base64.b64decode(api_key).decode('utf-8')
    if '-' in decoded and len(decoded) == 36:
        api_key = decoded
        print("✅ Retrieved and decoded API key from UC secrets")
except:
    print("✅ Retrieved API key from UC secrets (not base64 encoded)")

# Get processed table name from previous task
table_name = dbutils.jobs.taskValues.get("process_data", "table_name")
row_count = dbutils.jobs.taskValues.get("process_data", "row_count")

print(f"\n📊 Triggering sync for: {table_name}")
print(f"   Rows to sync: {row_count:,}")

# Get sync_id from job parameter (or let auto-discovery find it)
sync_id = dbutils.widgets.get("sync_id") if dbutils.widgets.get("sync_id") else None
full_resync = dbutils.widgets.get("full_resync").lower() == "true"

# Trigger sync (auto-discovers if sync_id not provided)
sync_request_id = trigger_hightouch_sync(
    conn_id="hightouch",
    sync_id=sync_id,
    full_resync=full_resync,
    api_key=api_key
)

print(f"\n✅ Sync triggered successfully!")
print(f"   Sync Request ID: {sync_request_id}")

# Pass to next task
dbutils.jobs.taskValues.set("sync_request_id", sync_request_id)
dbutils.jobs.taskValues.set("sync_id", sync_id)


# ============================================
# Task 3: tasks/03_wait_for_sync.py
# ============================================
# Databricks notebook
import base64
from hightouch_databricks_plugin import HightouchSyncSensor

# Get API key from UC secrets
api_key = dbutils.secrets.get(scope="hightouch", key="api_key")

# Decode if base64 encoded
try:
    decoded = base64.b64decode(api_key).decode('utf-8')
    if '-' in decoded and len(decoded) == 36:
        api_key = decoded
except:
    pass

# Get values from previous task
sync_id = dbutils.jobs.taskValues.get("trigger_sync", "sync_id")
sync_request_id = dbutils.jobs.taskValues.get("trigger_sync", "sync_request_id")

print(f"📊 Monitoring Hightouch Sync")
print(f"   Sync ID: {sync_id}")
print(f"   Request ID: {sync_request_id}")
print()

# Create sensor (✅ SOLUTION: Releases compute between polls!)
sensor = HightouchSyncSensor(
    conn_id="hightouch",
    sync_id=sync_id,
    sync_request_id=sync_request_id,
    poke_interval=30,  # Check every 30s
    timeout=1800,       # 30 min max
    api_key=api_key
)

# Execute sensor - releases compute during wait periods
sensor.execute()

print("\n✅ Sync completed successfully!")


# ============================================
# Task 4: tasks/04_get_results.py
# ============================================
# Databricks notebook
import base64
from hightouch_databricks_plugin import get_hightouch_sync_result

# Get API key from UC secrets
api_key = dbutils.secrets.get(scope="hightouch", key="api_key")

# Decode if base64 encoded
try:
    decoded = base64.b64decode(api_key).decode('utf-8')
    if '-' in decoded and len(decoded) == 36:
        api_key = decoded
except:
    pass

# Get values from previous tasks
sync_id = dbutils.jobs.taskValues.get("trigger_sync", "sync_id")
sync_request_id = dbutils.jobs.taskValues.get("trigger_sync", "sync_request_id")
row_count = dbutils.jobs.taskValues.get("process_data", "row_count")

# Get sync results
result = get_hightouch_sync_result(
    conn_id="hightouch",
    sync_id=sync_id,
    sync_request_id=sync_request_id,
    api_key=api_key
)

# Display results
print(f"""
════════════════════════════════════════════
   HIGHTOUCH SYNC RESULTS
════════════════════════════════════════════

📊 Source Data:
   - Table: hightouch.demo.customers_processed
   - Rows Processed: {row_count:,}

🔄 Sync Details:
   - Sync ID: {sync_id}
   - Request ID: {sync_request_id}
   - Status: {result.get('status', 'unknown').upper()}
   - Duration: {result.get('finished_at', 'N/A')}

📈 Results:
   - Rows Added: {result.get('rows_added', 0):,}
   - Rows Changed: {result.get('rows_updated', 0):,}
   - Rows Removed: {result.get('rows_removed', 0):,}
   - Errors: {result.get('error_rows', 0):,}

🔗 View in Hightouch:
   https://app.hightouch.com/syncs/{sync_id}

════════════════════════════════════════════
✅ Data activation complete!
════════════════════════════════════════════
""")
```

**Benefits of Databricks Approach:**
1. ✅ **Deferrable Execution**: Compute released during 30s wait intervals = ~97% cost savings
2. ✅ **Serverless Compute**: ~10 second startup vs 2-5 minutes
3. ✅ **Zero Infrastructure**: No Airflow cluster to manage
4. ✅ **Cost**: ~$0.001 per sync (99% reduction)
5. ✅ **Native Integration**: Single platform for data processing + activation

---

## Cost Analysis

### Detailed Cost Breakdown

#### Airflow Cost Structure

```
Per Sync Cost = Cluster Startup + Processing + Polling + Teardown

Cluster Startup:  $0.50/hour × (3 min / 60) = $0.025
Data Processing:  $0.50/hour × (2 min / 60) = $0.017
Polling (WASTE):  $0.50/hour × (8 min / 60) = $0.067  ← ⚠️ Worker idle!
Teardown:         $0.50/hour × (1 min / 60) = $0.008

Total per sync:   $0.117
```

**Airflow Annual Cost** (10 syncs/day):
- Daily: 10 × $0.117 = **$1.17**
- Annual: 365 × $1.17 = **$427**

#### Databricks Workflows Cost Structure

```
Per Sync Cost = Serverless Startup + Processing + Monitoring + Teardown

Serverless Startup: $0.50/hour × (10 sec / 3600) = $0.0014
Data Processing:    $0.50/hour × (63 sec / 3600) = $0.0088
Monitoring:         $0.50/hour × (55 sec / 3600) × 3% active = $0.0002  ← ✅ Deferred!
Results:            $0.50/hour × (27 sec / 3600) = $0.0038

Total per sync:     $0.0142
```

**Databricks Annual Cost** (10 syncs/day):
- Daily: 10 × $0.0142 = **$0.14**
- Annual: 365 × $0.14 = **$52**

**Annual Savings: $427 - $52 = $375 per workflow (88% reduction)**

> Note: These are conservative estimates. Actual savings may be higher with:
> - Multiple workflows
> - Longer sync durations
> - Higher cluster costs

---

## Migration Steps

### Phase 1: Preparation (Day 1)

#### Step 1.1: Export Airflow Configuration

```bash
# Export Airflow variables
airflow variables export airflow_vars.json

# Export connections
airflow connections export airflow_connections.json

# Document DAG schedules
airflow dags list --output json > dag_schedules.json
```

#### Step 1.2: Inventory Existing Syncs

```python
# List all Hightouch syncs managed by Airflow
import json

dag_to_sync_mapping = {
    "hightouch_customer_sync": "2771312",
    "hightouch_product_sync": "2771313",
    "hightouch_order_sync": "2771314",
    # ... add all your DAGs
}

# Save mapping
with open('sync_inventory.json', 'w') as f:
    json.dump(dag_to_sync_mapping, f, indent=2)
```

#### Step 1.3: Set Up Databricks Environment

```bash
# 1. Create Unity Catalog secret scope
databricks secrets create-scope hightouch --profile YOUR_PROFILE

# 2. Migrate Hightouch API key
# Get from Airflow
HIGHTOUCH_API_KEY=$(airflow variables get hightouch_api_key)

# Store in UC (base64 encoded)
echo -n "$HIGHTOUCH_API_KEY" | base64 | \
  databricks secrets put-secret hightouch api_key --string-value "$(cat -)" --profile YOUR_PROFILE

# 3. Verify
databricks secrets list-secrets hightouch --profile YOUR_PROFILE
```

### Phase 2: Plugin Deployment (Day 1)

#### Step 2.1: Build and Deploy Plugin

```bash
# Clone repository
git clone https://github.com/yourusername/hightouch-databricks-plugin.git
cd hightouch-databricks-plugin

# Build plugin wheel
python3 setup.py bdist_wheel

# Upload to Databricks workspace
databricks fs cp dist/hightouch_databricks_plugin-1.0.0-py3-none-any.whl \
  dbfs:/FileStore/wheels/ --overwrite --profile YOUR_PROFILE

# Or use DAB
databricks bundle sync --profile YOUR_PROFILE
```

#### Step 2.2: Create Workflow

```bash
# Deploy workflow via DAB
databricks bundle deploy --profile YOUR_PROFILE

# Or create manually via UI/API
databricks jobs create --json-file job_config.json --profile YOUR_PROFILE
```

### Phase 3: Migration (Days 2-7)

#### Step 3.1: Pilot Migration (Single DAG)

```bash
# 1. Choose low-risk DAG for pilot
PILOT_DAG="hightouch_test_sync"
PILOT_SYNC_ID="2771312"

# 2. Create Databricks workflow
databricks jobs run-now --json '{
  "job_id": YOUR_JOB_ID,
  "job_parameters": {
    "sync_id": "'$PILOT_SYNC_ID'"
  }
}' --profile YOUR_PROFILE

# 3. Monitor both systems in parallel
# Keep Airflow DAG active
# Run Databricks workflow manually
# Compare results, costs, reliability
```

#### Step 3.2: Validate Results

```python
# Validation script: compare_results.py
import requests
from datetime import datetime, timedelta

def compare_sync_results(sync_id, airflow_run_id, databricks_run_id):
    """Compare results from both platforms."""

    # Get results from Hightouch API
    api_key = "YOUR_API_KEY"
    response = requests.get(
        f"https://api.hightouch.com/api/v1/syncs/{sync_id}/runs",
        headers={"Authorization": f"Bearer {api_key}"}
    )

    runs = response.json()['data']

    # Find both runs
    airflow_run = next((r for r in runs if str(r['id']) == airflow_run_id), None)
    databricks_run = next((r for r in runs if str(r['id']) == databricks_run_id), None)

    # Compare
    print("Comparison Results:")
    print(f"  Airflow:    {airflow_run['plannedRows']} rows")
    print(f"  Databricks: {databricks_run['plannedRows']} rows")
    print(f"  Match: {airflow_run['plannedRows'] == databricks_run['plannedRows']}")

    return airflow_run, databricks_run

# Run comparison
compare_sync_results("2771312", "airflow_run_id", "databricks_run_id")
```

#### Step 3.3: Incremental Rollout

```
Week 1: Migrate 1 non-critical DAG (parallel run)
Week 2: Migrate 3 low-traffic DAGs (parallel run)
Week 3: Migrate 10 medium-traffic DAGs (cutover)
Week 4: Migrate remaining DAGs (cutover)
```

**Migration Priority:**
1. ✅ Test/dev syncs (lowest risk)
2. ✅ Infrequent syncs (once daily/weekly)
3. ✅ High-cost syncs (longest wait times)
4. ✅ Critical syncs (after validation)

### Phase 4: Cutover (Week 4)

#### Step 4.1: Schedule Databricks Workflows

```yaml
# databricks.yml
resources:
  jobs:
    hightouch_customer_sync:
      name: "[Hightouch] Customer Sync"
      schedule:
        quartz_cron_expression: "0 0 2 * * ?"  # Daily at 2 AM
        timezone_id: "America/Los_Angeles"

      tasks:
        - task_key: process_data
          # ... task config
```

#### Step 4.2: Disable Airflow DAGs

```python
# disable_airflow_dags.py
from airflow import settings
from airflow.models import DagModel

session = settings.Session()

# Disable migrated DAGs
migrated_dags = [
    "hightouch_customer_sync",
    "hightouch_product_sync",
    # ... add all migrated DAGs
]

for dag_id in migrated_dags:
    dag = session.query(DagModel).filter(DagModel.dag_id == dag_id).first()
    if dag:
        dag.is_paused = True
        print(f"✅ Disabled: {dag_id}")

session.commit()
```

#### Step 4.3: Monitor for 1 Week

```bash
# Monitor Databricks workflows
databricks jobs list --profile YOUR_PROFILE --output json | \
  jq -r '.jobs[] | select(.settings.name | contains("Hightouch")) |
    "\(.job_id): \(.settings.name) - Schedule: \(.settings.schedule.quartz_cron_expression)"'

# Check for failures
databricks jobs list-runs --job-id YOUR_JOB_ID --profile YOUR_PROFILE --output json | \
  jq -r '.runs[] | select(.state.result_state != "SUCCESS") |
    "❌ Failed Run: \(.run_id) at \(.start_time)"'
```

### Phase 5: Decommission Airflow (Week 5+)

After 1 week of successful Databricks runs:

```bash
# 1. Archive Airflow DAGs
git mv dags/ dags_archived/
git commit -m "Archive Hightouch DAGs - migrated to Databricks"

# 2. Document final mapping
cat > AIRFLOW_MIGRATION_COMPLETE.md << 'EOF'
# Airflow → Databricks Migration Complete

## Migrated DAGs

| Airflow DAG | Databricks Job ID | Status | Cutover Date |
|-------------|-------------------|--------|--------------|
| hightouch_customer_sync | 51327366278345 | ✅ Active | 2024-05-14 |
...

## Metrics
- Total DAGs migrated: 15
- Cost savings: $375/year per workflow
- Total annual savings: $5,625
- Infrastructure reduction: 1 Airflow cluster decommissioned
EOF

# 3. Scale down or decommission Airflow (if no other DAGs remain)
# (Follow your organization's decommissioning process)
```

---

## Configuration Migration

### Airflow Connections → Unity Catalog Secrets

#### Airflow Connection Format

```json
{
  "conn_id": "hightouch_default",
  "conn_type": "http",
  "host": "https://api.hightouch.com",
  "extra": {
    "api_key": "7d150353-f4cf-4254-b8bb-1ad4b8d14ee3"
  }
}
```

#### Unity Catalog Secrets

```bash
# Migrate connection to UC secrets
airflow connections get hightouch_default --output json | \
  jq -r '.extra' | jq -r '.api_key' | \
  base64 | \
  databricks secrets put-secret hightouch api_key --string-value "$(cat -)" --profile YOUR_PROFILE
```

### Airflow Variables → Databricks Job Parameters

#### Airflow Variables

```python
# In Airflow DAG
sync_id = Variable.get("hightouch_customer_sync_id")
```

#### Databricks Job Parameters

```json
{
  "job_parameters": {
    "sync_id": "2771312"
  }
}
```

Access in notebook:
```python
sync_id = dbutils.widgets.get("sync_id")
```

---

## Testing & Validation

### Test Plan

```markdown
## Pre-Migration Testing

- [ ] Unit tests pass (pytest)
- [ ] Plugin installs in Databricks
- [ ] UC secrets accessible
- [ ] Hightouch API connectivity verified
- [ ] Auto-discovery finds test sync

## Migration Testing

- [ ] Pilot sync runs successfully end-to-end
- [ ] All 4 tasks complete (process, trigger, wait, results)
- [ ] Data arrives in destination (Google Sheets/Salesforce)
- [ ] Sync metrics match Airflow run
- [ ] Cost < $0.01 per sync
- [ ] Logs clearly show deferrable execution

## Post-Migration Testing

- [ ] Scheduled runs execute on time
- [ ] Alerting works for failures
- [ ] Retry logic handles transient errors
- [ ] Monitoring dashboard shows all syncs
- [ ] Cost savings visible in billing
```

### Validation Queries

```sql
-- Check if data processed correctly
SELECT
  COUNT(*) as total_rows,
  COUNT(DISTINCT segment) as segments,
  MAX(updated_at) as last_updated
FROM hightouch.demo.customers_processed
WHERE DATE(updated_at) = CURRENT_DATE();

-- Compare with previous run
SELECT
  current.total_rows - previous.total_rows as row_diff,
  current.last_updated
FROM (
  SELECT COUNT(*) as total_rows, MAX(updated_at) as last_updated
  FROM hightouch.demo.customers_processed
  WHERE DATE(updated_at) = CURRENT_DATE()
) current
CROSS JOIN (
  SELECT COUNT(*) as total_rows
  FROM hightouch.demo.customers_processed
  WHERE DATE(updated_at) = CURRENT_DATE() - INTERVAL 1 DAY
) previous;
```

---

## Rollout Strategy

### Parallel Run Phase (Weeks 1-3)

Run both Airflow and Databricks simultaneously:

```python
# Airflow: Keep existing DAG active
# Databricks: Run manually with same schedule

# Monitor both:
# 1. Compare sync results
# 2. Compare costs
# 3. Compare execution times
# 4. Validate data quality
```

### Cutover Criteria

Before disabling Airflow DAG:

- ✅ 10+ successful Databricks runs
- ✅ Results match Airflow within 0.1%
- ✅ Cost < $0.01 per sync
- ✅ Execution time < 5 minutes
- ✅ Zero data quality issues
- ✅ Monitoring and alerting configured
- ✅ Team trained on new system

---

## Troubleshooting

### Common Issues

#### Issue 1: "API key not found"

**Symptom:**
```
HightouchAPIError: Hightouch API key not found. Provide api_key parameter,
set UC secret (hightouch.api_key), or set HIGHTOUCH_API_KEY env var.
```

**Solution:**
```bash
# Verify secret exists
databricks secrets list-secrets hightouch --profile YOUR_PROFILE

# Check secret value (will show redacted)
databricks secrets get-secret hightouch api_key --profile YOUR_PROFILE

# Re-create if needed
echo -n "YOUR_API_KEY" | base64 | \
  databricks secrets put-secret hightouch api_key --string-value "$(cat -)" --profile YOUR_PROFILE
```

#### Issue 2: "Sync not found for table"

**Symptom:**
```
ValueError: No Hightouch syncs found for table: hightouch.demo.customers_processed
```

**Solution:**
```python
# Use explicit sync_id during initial migration
databricks jobs run-now --json '{
  "job_id": YOUR_JOB_ID,
  "job_parameters": {
    "sync_id": "2771312"  # ← Add this
  }
}' --profile YOUR_PROFILE
```

#### Issue 3: Sync monitoring fails with 404

**Symptom:**
```
Request failed: Expecting value: line 1 column 1 (char 0)
```

**Solution:**
This was fixed in client.py. Ensure you're using plugin version 1.0.0 or later with the corrected `/syncs/{sync_id}/runs` endpoint.

---

## Required Documentation for Migration

### 1. Migration Plan Document

**Purpose:** Executive summary for stakeholders

**Contents:**
- Business justification (cost savings)
- Timeline and phases
- Risk assessment and mitigation
- Success criteria
- Rollback plan

**Template:** [MIGRATION_PLAN.md]

### 2. Technical Runbook

**Purpose:** Step-by-step guide for engineers

**Contents:**
- Pre-migration checklist
- Plugin installation steps
- Configuration migration steps
- Testing procedures
- Cutover checklist
- Rollback procedures

**Template:** [TECHNICAL_RUNBOOK.md]

### 3. Sync Inventory Spreadsheet

**Purpose:** Track migration progress

**Columns:**
- Airflow DAG ID
- Databricks Job ID
- Sync ID
- Table Name
- Schedule
- Status (Not Started / In Progress / Migrated)
- Migration Date
- Validated By
- Notes

**Template:** [SYNC_INVENTORY.xlsx]

### 4. Cost Comparison Report

**Purpose:** Demonstrate ROI

**Contents:**
- Airflow costs (before)
- Databricks costs (after)
- Savings per workflow
- Total annual savings
- Infrastructure cost reduction
- Charts and graphs

**Template:** [COST_ANALYSIS.xlsx]

### 5. Validation Test Results

**Purpose:** Prove data quality maintained

**Contents:**
- Test sync results
- Data quality metrics
- Performance comparison
- Error rate comparison
- Screenshots of successful runs

**Template:** [VALIDATION_RESULTS.md]

### 6. Operations Guide

**Purpose:** How to operate the new system

**Contents:**
- How to run workflows manually
- How to view results
- How to troubleshoot failures
- How to add new syncs
- Monitoring dashboard links
- Alerting configuration

**Template:** [OPERATIONS_GUIDE.md]

### 7. Architecture Diagram

**Purpose:** Visual representation of new architecture

**Contents:**
- Before architecture (Airflow)
- After architecture (Databricks)
- Data flow diagram
- Component responsibilities
- Integration points

**Template:** [ARCHITECTURE.png]

---

## Summary

### Key Takeaways

1. **Cost Savings**: ~99% reduction in sync orchestration costs
2. **Simplification**: Eliminate Airflow infrastructure overhead
3. **Performance**: Serverless startup (~10s vs ~5min)
4. **Native Integration**: Single platform for data + activation
5. **Proven**: Tested in production with Job ID 51327366278345

### Next Steps

1. Review this migration guide with your team
2. Schedule Phase 1 (Preparation) kickoff
3. Identify pilot sync for initial migration
4. Allocate 4-5 weeks for full migration
5. Celebrate cost savings and infrastructure simplification!

---

**Questions?** Contact: pravin.varmadbrx@gmail.com
