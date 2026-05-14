# Databricks notebook source
# MAGIC %md
# MAGIC # Task 2: Trigger Hightouch Sync
# MAGIC
# MAGIC This task triggers a Hightouch sync after data processing completes.
# MAGIC It uses the Hightouch Databricks plugin to initiate the sync via API.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Install Plugin
# MAGIC
# MAGIC Note: Plugin is installed via job libraries configuration in DAB

# COMMAND ----------

# MAGIC %md
# MAGIC ## Get Configuration from Widgets or Job Parameters

# COMMAND ----------

# Get parameters from job parameters or widgets
dbutils.widgets.text("sync_id", "", "Hightouch Sync ID (optional - will auto-discover if not provided)")
dbutils.widgets.text("full_resync", "false", "Full Resync (true/false)")

sync_id = dbutils.widgets.get("sync_id")
full_resync = dbutils.widgets.get("full_resync").lower() == "true"

print(f"Configuration:")
print(f"  Sync ID (manual): {sync_id if sync_id else 'Not provided - will auto-discover'}")
print(f"  Full Resync: {full_resync}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Get Context from Upstream Task

# COMMAND ----------

# Get processed table info from upstream task
try:
    processed_table = dbutils.jobs.taskValues.get(
        taskKey="process_data",
        key="processed_table",
        debugValue="hightouch.demo.customers_processed"
    )
    row_count = dbutils.jobs.taskValues.get(
        taskKey="process_data",
        key="row_count",
        debugValue="0"
    )

    print(f"\nUpstream task completed:")
    print(f"  Table: {processed_table}")
    print(f"  Rows: {row_count}")
except Exception as e:
    print(f"⚠️  Could not get upstream task values: {e}")
    print("   Proceeding with sync anyway...")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Auto-Discover Sync ID (if not provided)

# COMMAND ----------

# Get Hightouch API key from UC secrets
import base64
api_key = dbutils.secrets.get(scope="hightouch", key="api_key")

# Decode if base64 encoded
try:
    decoded = base64.b64decode(api_key).decode('utf-8')
    # Check if it looks like a valid API key (UUID format)
    if '-' in decoded and len(decoded) == 36:
        api_key = decoded
        print("\n✅ Retrieved and decoded API key from UC secrets")
    else:
        print("\n✅ Retrieved API key from UC secrets")
except:
    print("\n✅ Retrieved API key from UC secrets (not base64 encoded)")

# If sync_id not provided, auto-discover from processed table
if not sync_id:
    print("\n" + "=" * 60)
    print("Auto-discovering Hightouch syncs for table...")
    print("=" * 60)

    from hightouch_databricks_plugin import HightouchClient

    # Initialize client with explicit API key
    client = HightouchClient(api_key=api_key)

    # Find syncs for the processed table
    matching_syncs = client.find_syncs_for_table(processed_table)

    if not matching_syncs:
        raise ValueError(
            f"No Hightouch syncs found for table: {processed_table}\n"
            f"Please either:\n"
            f"  1. Create a sync in Hightouch UI for this table, OR\n"
            f"  2. Provide sync_id parameter explicitly"
        )

    if len(matching_syncs) == 1:
        sync_id = matching_syncs[0]
        print(f"✅ Found 1 sync for table '{processed_table}':")
        print(f"   Sync ID: {sync_id}")
    else:
        # Multiple syncs found - use first one and log others
        sync_id = matching_syncs[0]
        print(f"⚠️  Found {len(matching_syncs)} syncs for table '{processed_table}':")
        for i, sid in enumerate(matching_syncs, 1):
            marker = "👉 USING" if i == 1 else "   "
            print(f"   {marker} Sync ID: {sid}")
        print(f"\nℹ️  Using first sync. To trigger a different sync, provide sync_id parameter.")

    print("=" * 60)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Trigger Hightouch Sync

# COMMAND ----------

from hightouch_databricks_plugin import trigger_hightouch_sync

print(f"\nTriggering Hightouch sync: {sync_id}")
print("=" * 60)

try:
    # Trigger sync with explicit API key
    sync_request_id = trigger_hightouch_sync(
        conn_id="hightouch",
        sync_id=sync_id,
        full_resync=full_resync,
        api_key=api_key  # Pass API key explicitly
    )

    print(f"✅ Sync triggered successfully!")
    print(f"   Sync Request ID: {sync_request_id}")
    print(f"   Hightouch URL: https://app.hightouch.com/syncs/{sync_id}/runs/{sync_request_id}")

    # Store sync_request_id for downstream sensor task
    dbutils.jobs.taskValues.set(key="sync_request_id", value=sync_request_id)
    dbutils.jobs.taskValues.set(key="sync_id", value=sync_id)

    print(f"\n✅ Task values set for sensor task:")
    print(f"   sync_request_id: {sync_request_id}")
    print(f"   sync_id: {sync_id}")

except Exception as e:
    print(f"❌ Failed to trigger sync: {e}")
    raise

# COMMAND ----------

# MAGIC %md
# MAGIC ## Task Complete
# MAGIC
# MAGIC The Hightouch sync has been triggered.
# MAGIC The next task (sensor) will monitor its progress.
