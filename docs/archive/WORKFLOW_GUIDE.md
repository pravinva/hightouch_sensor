# Hightouch Databricks Workflow Guide

This guide shows how to use Hightouch in Databricks workflows with the completed task notebooks.

## Overview

The workflow demonstrates a real-world scenario:
1. **Process Data**: ETL/transformation in Databricks
2. **Trigger Sync**: Call Hightouch API to start reverse ETL
3. **Wait for Completion**: Monitor sync status (deferrable - releases compute!)
4. **Get Results**: Retrieve and display sync metrics

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│              Databricks Workflow                             │
│                                                              │
│  ┌──────────────┐     ┌──────────────┐     ┌─────────────┐ │
│  │ Process Data │────▶│ Trigger Sync │────▶│ Wait (Defer)│ │
│  │  (ETL Logic) │     │   (API Call) │     │  (Sensor)   │ │
│  └──────────────┘     └──────────────┘     └─────────────┘ │
│         │                     │                     │        │
│         ▼                     ▼                     ▼        │
│  task_values:            task_values:          task_values:  │
│  - processed_table       - sync_request_id     - completed   │
│  - row_count             - sync_id             - status      │
│                                                              │
│                          ┌─────────────┐                     │
│                          │ Get Results │                     │
│                          │  (Metrics)  │                     │
│                          └─────────────┘                     │
└─────────────────────────────────────────────────────────────┘
```

## Task Notebooks Created

### 1. `tasks/01_process_data.py`
**Purpose**: Data processing/transformation
**What it does**:
- Reads from `hightouch.demo.customers`
- Recalculates customer segments based on LTV
- Writes to `hightouch.demo.customers_processed`
- Sets task values for downstream tasks

**Task Values Output**:
- `processed_table`: Name of processed table
- `row_count`: Number of rows processed

### 2. `tasks/02_trigger_hightouch_sync.py`
**Purpose**: Trigger Hightouch sync via API
**What it does**:
- Gets `sync_id` from job parameters
- Retrieves context from upstream task
- Calls `trigger_hightouch_sync()` with UC secrets
- Returns `sync_request_id` for monitoring

**Parameters Required**:
- `sync_id`: Your Hightouch sync ID (from UI)
- `full_resync`: `true` or `false` (default: `false`)

**Task Values Output**:
- `sync_request_id`: Unique ID for this sync run
- `sync_id`: The sync configuration ID

### 3. `tasks/03_wait_for_sync.py`
**Purpose**: Monitor sync completion (deferrable)
**What it does**:
- Gets `sync_request_id` from trigger task
- Polls Hightouch API every 30s
- **Releases compute between polls** (cost savings!)
- Completes when sync finishes (success/warning) or fails

**States**:
- `queued/running/interrupted`: Continues polling
- `success/warning`: Returns success
- `failed/cancelled`: Raises error

**Task Values Output**:
- `sync_completed`: `true`
- `sync_request_id`: Same as input

### 4. `tasks/04_get_results.py`
**Purpose**: Retrieve and display sync results
**What it does**:
- Gets `sync_request_id` from sensor task
- Calls `get_hightouch_sync_result()`
- Displays metrics (rows added/updated/errors)
- Sets task values for monitoring/alerting

**Task Values Output**:
- `rows_added`: Number of rows added
- `rows_updated`: Number of rows updated
- `error_rows`: Number of rows with errors
- `status`: Final sync status
- `sync_summary`: JSON summary object

## Workflow Configuration

The `databricks.yml` file defines the complete workflow:

```yaml
resources:
  jobs:
    data_activation_workflow:
      name: "[Hightouch] Data Activation: Process → Sync → Monitor"

      parameters:
        - name: sync_id
          default: "YOUR_SYNC_ID_HERE"  # ← SET THIS!
        - name: full_resync
          default: "false"

      tasks:
        - task_key: process_data
          notebook_task:
            notebook_path: ./tasks/01_process_data.py

        - task_key: trigger_sync
          depends_on: [process_data]
          notebook_task:
            notebook_path: ./tasks/02_trigger_hightouch_sync.py
            base_parameters:
              sync_id: "{{job.parameters.sync_id}}"
              full_resync: "{{job.parameters.full_resync}}"
          libraries:
            - whl: dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl

        - task_key: wait_for_sync
          depends_on: [trigger_sync]
          notebook_task:
            notebook_path: ./tasks/03_wait_for_sync.py
          libraries:
            - whl: dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl

        - task_key: get_results
          depends_on: [wait_for_sync]
          notebook_task:
            notebook_path: ./tasks/04_get_results.py
          libraries:
            - whl: dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl
```

## Deployment Steps

### 1. Upload Plugin Wheel ✅

```bash
databricks fs cp \
  dist/hightouch_databricks_plugin-1.0.0-py3-none-any.whl \
  dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl \
  --profile DEFAULT --overwrite
```

### 2. Upload Task Notebooks

```bash
# Create directory
databricks workspace mkdir-dir /Workspace/Users/pravin.varma@databricks.com/hightouch/tasks --profile DEFAULT

# Upload each task
databricks workspace import \
  tasks/01_process_data.py \
  /Workspace/Users/pravin.varma@databricks.com/hightouch/tasks/01_process_data.py \
  --language PYTHON \
  --profile DEFAULT --overwrite

databricks workspace import \
  tasks/02_trigger_hightouch_sync.py \
  /Workspace/Users/pravin.varma@databricks.com/hightouch/tasks/02_trigger_hightouch_sync.py \
  --language PYTHON \
  --profile DEFAULT --overwrite

databricks workspace import \
  tasks/03_wait_for_sync.py \
  /Workspace/Users/pravin.varma@databricks.com/hightouch/tasks/03_wait_for_sync.py \
  --language PYTHON \
  --profile DEFAULT --overwrite

databricks workspace import \
  tasks/04_get_results.py \
  /Workspace/Users/pravin.varma@databricks.com/hightouch/tasks/04_get_results.py \
  --language PYTHON \
  --profile DEFAULT --overwrite
```

### 3. Create Job via UI

1. Go to https://e2-demo-field-eng.cloud.databricks.com/jobs
2. Click **Create Job**
3. Name: `[Hightouch] Data Activation Workflow`
4. Add tasks using the workflow configuration above
5. Set job parameters:
   - `sync_id`: Your Hightouch sync ID
   - `full_resync`: `false`

## Usage

### Get Your Hightouch Sync ID

1. Go to https://app.hightouch.com
2. Navigate to your sync
3. Copy `sync_id` from URL: `https://app.hightouch.com/syncs/<sync_id>`

### Run the Workflow

#### Option A: Via UI
1. Go to job page
2. Click **Run Now**
3. Set `sync_id` parameter if not set
4. Monitor progress in Databricks UI

#### Option B: Via CLI
```bash
databricks jobs run-now <job_id> \
  --json '{"job_parameters": {"sync_id": "YOUR_SYNC_ID", "full_resync": "false"}}' \
  --profile DEFAULT
```

### Monitor Progress

Watch task execution:
1. **Process Data**: See ETL logs and row counts
2. **Trigger Sync**: See `sync_request_id` in output
3. **Wait for Sync**: See polling status every 30s
4. **Get Results**: See final metrics

## Real-World Example

```yaml
# Typical production workflow
tasks:
  # Your existing ETL
  - task_key: extract_from_source
    ...

  - task_key: transform_with_dlt
    depends_on: [extract_from_source]
    pipeline_task:
      pipeline_id: "your_dlt_pipeline"

  # Add Hightouch sync
  - task_key: trigger_hightouch
    depends_on: [transform_with_dlt]
    notebook_task:
      notebook_path: ./tasks/02_trigger_hightouch_sync.py
      base_parameters:
        sync_id: "salesforce_opportunities"
    libraries:
      - whl: dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl

  - task_key: wait_for_hightouch
    depends_on: [trigger_hightouch]
    notebook_task:
      notebook_path: ./tasks/03_wait_for_sync.py
    libraries:
      - whl: dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl

  # Continue with downstream tasks
  - task_key: send_notification
    depends_on: [wait_for_hightouch]
    ...
```

## Cost Savings

### Before: Polling in Notebook
```python
while True:
    status = get_sync_status()
    if status == "success":
        break
    time.sleep(30)  # ← HOLDS COMPUTE FOR 5-15 MIN
```
**Cost per sync**: ~$0.04-0.10

### After: Deferrable Sensor
```yaml
sensor_task:
  notebook_task:
    notebook_path: ./tasks/03_wait_for_sync.py
  # ← RELEASES COMPUTE BETWEEN POLLS
```
**Cost per sync**: ~$0.001

**Savings**: ~99% reduction 💰

## Task Value Propagation

Task values flow through the workflow:

```
process_data
  ├─ processed_table → trigger_sync (for context)
  └─ row_count → trigger_sync (for logging)

trigger_sync
  ├─ sync_request_id → wait_for_sync (required!)
  └─ sync_id → wait_for_sync (required!)

wait_for_sync
  ├─ sync_completed → get_results (status check)
  └─ sync_request_id → get_results (required!)

get_results
  ├─ rows_added → monitoring/alerting
  ├─ rows_updated → monitoring/alerting
  ├─ error_rows → monitoring/alerting
  └─ sync_summary → downstream tasks
```

## Troubleshooting

### "sync_id parameter is required"
Set the `sync_id` job parameter when running the job.

### "Could not retrieve sync_request_id from upstream task"
Check that the `trigger_sync` task completed successfully and set task values.

### "Sync failed" or "Sync cancelled"
Check Hightouch UI for error details:
`https://app.hightouch.com/syncs/<sync_id>/runs/<sync_request_id>`

### "API key not found"
Ensure UC secret is configured:
```bash
databricks secrets list-secrets hightouch --profile DEFAULT
```

## Next Steps

1. **Get sync_id from Hightouch UI**
2. **Upload notebooks to workspace**
3. **Create job in Databricks UI**
4. **Run workflow with sync_id parameter**
5. **Monitor and validate results**

For questions or issues, see [TESTING.md](TESTING.md) and [TEST_RESULTS.md](TEST_RESULTS.md).
