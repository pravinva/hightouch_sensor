# Databricks notebook source
# MAGIC %md
# MAGIC # Task 4: Get Sync Results
# MAGIC
# MAGIC This task retrieves and displays the Hightouch sync results.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Install Plugin
# MAGIC
# MAGIC Note: Plugin is installed via job libraries configuration in DAB

# COMMAND ----------

# MAGIC %md
# MAGIC ## Get Sync Info from Upstream Tasks

# COMMAND ----------

import json

# Get Hightouch API key from UC secrets
import base64
api_key = dbutils.secrets.get(scope="hightouch", key="api_key")

# Decode if base64 encoded
try:
    decoded = base64.b64decode(api_key).decode('utf-8')
    # Check if it looks like a valid API key (UUID format)
    if '-' in decoded and len(decoded) == 36:
        api_key = decoded
        print("✅ Retrieved and decoded API key from UC secrets\n")
    else:
        print("✅ Retrieved API key from UC secrets\n")
except:
    print("✅ Retrieved API key from UC secrets (not base64 encoded)\n")

# Get sync info
sync_id = dbutils.jobs.taskValues.get(
    taskKey="trigger_sync",
    key="sync_id",
    debugValue=""
)
sync_request_id = dbutils.jobs.taskValues.get(
    taskKey="wait_for_sync",
    key="sync_request_id",
    debugValue=""
)

print(f"Retrieving results for:")
print(f"  Sync ID: {sync_id}")
print(f"  Sync Request ID: {sync_request_id}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Retrieve Sync Results

# COMMAND ----------

from hightouch_databricks_plugin import get_hightouch_sync_result

result_json = get_hightouch_sync_result(
    conn_id="hightouch",
    sync_id=sync_id,
    sync_request_id=sync_request_id,
    api_key=api_key  # Pass API key explicitly
)

result = json.loads(result_json)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Display Results

# COMMAND ----------

print("\n" + "=" * 60)
print("Hightouch Sync Results")
print("=" * 60)
print(f"Status: {result['status']}")
print(f"")
print(f"Rows Added:    {result['rows_added']:,}")
print(f"Rows Updated:  {result['rows_updated']:,}")
print(f"Rows Removed:  {result['rows_removed']:,}")
print(f"Error Rows:    {result.get('error_rows', 0):,}")
print(f"")
print(f"Completion:    {result.get('completion_ratio', 1.0) * 100:.1f}%")

if result.get('error_message'):
    print(f"\n⚠️  Error Message: {result['error_message']}")

print("=" * 60)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Store Results for Monitoring/Alerting

# COMMAND ----------

# Store key metrics for monitoring
dbutils.jobs.taskValues.set(key="rows_added", value=str(result['rows_added']))
dbutils.jobs.taskValues.set(key="rows_updated", value=str(result['rows_updated']))
dbutils.jobs.taskValues.set(key="error_rows", value=str(result.get('error_rows', 0)))
dbutils.jobs.taskValues.set(key="status", value=result['status'])

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create Summary for Downstream Tasks

# COMMAND ----------

summary = {
    "sync_id": sync_id,
    "sync_request_id": sync_request_id,
    "status": result['status'],
    "total_rows_affected": result['rows_added'] + result['rows_updated'] + result['rows_removed'],
    "error_rows": result.get('error_rows', 0),
    "success_rate": (1 - (result.get('error_rows', 0) / max(result['rows_added'] + result['rows_updated'], 1))) * 100
}

print("\nSync Summary:")
print(json.dumps(summary, indent=2))

# Store as JSON string for downstream tasks
dbutils.jobs.taskValues.set(key="sync_summary", value=json.dumps(summary))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Task Complete
# MAGIC
# MAGIC Results have been retrieved and stored.
# MAGIC Downstream tasks can access metrics via task values.
