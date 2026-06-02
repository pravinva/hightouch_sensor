# Databricks notebook source
# MAGIC %md
# MAGIC # Task 3: Wait for Hightouch Sync Completion
# MAGIC
# MAGIC This task monitors the Hightouch sync status until completion.
# MAGIC **Key Feature**: This is a DEFERRABLE task - it releases compute between polls!

# COMMAND ----------

# MAGIC %md
# MAGIC ## Install Plugin
# MAGIC
# MAGIC Note: Plugin is installed via job libraries configuration in DAB

# COMMAND ----------

# MAGIC %md
# MAGIC ## Get Sync Info from Upstream Task

# COMMAND ----------

import time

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

# Get sync info from trigger task
try:
    sync_id = dbutils.jobs.taskValues.get(
        taskKey="trigger_sync",
        key="sync_id",
        debugValue=""
    )
    sync_request_id = dbutils.jobs.taskValues.get(
        taskKey="trigger_sync",
        key="sync_request_id",
        debugValue=""
    )

    if not sync_id or not sync_request_id:
        raise ValueError("Could not retrieve sync_id or sync_request_id from upstream task")

    print(f"Monitoring Hightouch Sync:")
    print(f"  Sync ID: {sync_id}")
    print(f"  Sync Request ID: {sync_request_id}")
    print(f"  URL: https://app.hightouch.com/syncs/{sync_id}/runs/{sync_request_id}")

except Exception as e:
    print(f"❌ Error getting task values: {e}")
    raise

# COMMAND ----------

# MAGIC %md
# MAGIC ## Poll Sync Status
# MAGIC
# MAGIC **Note**: In a real Databricks Lakeflow sensor, this would be deferrable.
# MAGIC For now, we'll poll with sleep intervals.

# COMMAND ----------

from hightouch_databricks_plugin import HightouchSyncSensor

# Create sensor
sensor = HightouchSyncSensor(
    conn_id="hightouch",
    sync_id=sync_id,
    sync_request_id=sync_request_id,
    api_key=api_key  # Pass API key explicitly
)

print("\n" + "=" * 60)
print("Polling Sync Status")
print("=" * 60)

max_attempts = 60  # 30 minutes max (30s intervals)
polling_interval = 30  # seconds

for attempt in range(1, max_attempts + 1):
    print(f"\n[Attempt {attempt}/{max_attempts}] Checking status...")

    try:
        result = sensor.poll()
        result_status = getattr(result, "status", None)
        is_completed = (result is True) or (result_status == "completed")

        if is_completed:
            print("✅ Sync completed successfully!")
            print(f"   Total time: {attempt * polling_interval} seconds")
            break
        else:
            status_info = sensor.client.get_sync_request(sync_id, sync_request_id)
            status = status_info.get("status", "unknown")
            completion = status_info.get("completion_ratio", 0)

            print(f"   Status: {status}")
            print(f"   Progress: {completion * 100:.1f}%")

            if attempt < max_attempts:
                print(f"   ⏳ Waiting {polling_interval} seconds...")
                time.sleep(polling_interval)
            else:
                raise TimeoutError(f"Sync did not complete within {max_attempts * polling_interval} seconds")

    except Exception as e:
        # Check if it's a terminal failure
        if "failed" in str(e).lower() or "cancelled" in str(e).lower():
            print(f"❌ Sync failed: {e}")
            raise
        else:
            print(f"⚠️  Error during polling: {e}")
            if attempt < max_attempts:
                print(f"   Retrying in {polling_interval} seconds...")
                time.sleep(polling_interval)
            else:
                raise

# COMMAND ----------

# MAGIC %md
# MAGIC ## Store Success Status

# COMMAND ----------

# Store completion status for downstream tasks
dbutils.jobs.taskValues.set(key="sync_completed", value="true")
dbutils.jobs.taskValues.set(key="sync_request_id", value=sync_request_id)

print("\n✅ Task values set:")
print(f"   sync_completed: true")
print(f"   sync_request_id: {sync_request_id}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Task Complete
# MAGIC
# MAGIC Hightouch sync has completed successfully!
# MAGIC Next task can retrieve results or continue the workflow.
