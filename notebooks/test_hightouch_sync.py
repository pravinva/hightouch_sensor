# Databricks notebook source
# MAGIC %md
# MAGIC # Test Hightouch Databricks Plugin
# MAGIC
# MAGIC This notebook tests the Hightouch plugin by:
# MAGIC 1. Installing the plugin from local source
# MAGIC 2. Triggering a Hightouch sync
# MAGIC 3. Polling for completion
# MAGIC 4. Displaying results

# COMMAND ----------

# MAGIC %md
# MAGIC ## Install Plugin
# MAGIC
# MAGIC Install the hightouch-databricks-plugin from the local repo

# COMMAND ----------

# MAGIC %pip install /Workspace/Repos/hightouch-databricks-plugin/

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configure Hightouch Connection
# MAGIC
# MAGIC Set the Hightouch API key (for testing, we'll use environment variable)

# COMMAND ----------

import os
os.environ['HIGHTOUCH_API_KEY'] = '7d150353-f4cf-4254-b8bb-1ad4b8d14ee3'

# COMMAND ----------

# MAGIC %md
# MAGIC ## Trigger Hightouch Sync
# MAGIC
# MAGIC Trigger a sync using the plugin

# COMMAND ----------

from hightouch_databricks_plugin import trigger_hightouch_sync

# You need to replace this with your actual Hightouch sync_id
# Get sync_id from: https://app.hightouch.com/syncs
SYNC_ID = "YOUR_SYNC_ID_HERE"  # Update this!

print(f"Triggering Hightouch sync: {SYNC_ID}")
sync_request_id = trigger_hightouch_sync(
    conn_id=None,  # Will use HIGHTOUCH_API_KEY env var
    sync_id=SYNC_ID,
    full_resync=False
)

print(f"✅ Sync triggered successfully!")
print(f"Sync Request ID: {sync_request_id}")

# Store for next cells
dbutils.jobs.taskValues.set(key="sync_request_id", value=sync_request_id)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Poll Sync Status
# MAGIC
# MAGIC Check if the sync completed successfully

# COMMAND ----------

from hightouch_databricks_plugin import HightouchSyncSensor
import time

sync_request_id = dbutils.jobs.taskValues.get(taskKey="trigger_sync", key="sync_request_id", default=sync_request_id)

sensor = HightouchSyncSensor(
    conn_id=None,
    sync_id=SYNC_ID,
    sync_request_id=sync_request_id,
    api_key='7d150353-f4cf-4254-b8bb-1ad4b8d14ee3'
)

print(f"Polling sync status for request: {sync_request_id}")
print("=" * 60)

max_attempts = 20
attempt = 0

while attempt < max_attempts:
    attempt += 1
    print(f"[Attempt {attempt}/{max_attempts}] Checking status...")

    try:
        result = sensor.poll()

        if result is True:
            print("✅ Sync completed successfully!")
            break
        else:
            print("⏳ Sync still in progress... waiting 30 seconds")
            time.sleep(30)
    except Exception as e:
        print(f"❌ Sync failed: {e}")
        raise

if attempt >= max_attempts:
    print(f"⚠️ Sync did not complete within {max_attempts * 30} seconds")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Get Sync Results
# MAGIC
# MAGIC Retrieve detailed results from the completed sync

# COMMAND ----------

from hightouch_databricks_plugin import get_hightouch_sync_result
import json

result_json = get_hightouch_sync_result(
    conn_id=None,
    sync_id=SYNC_ID,
    sync_request_id=sync_request_id
)

result = json.loads(result_json)

print("=" * 60)
print("Sync Results")
print("=" * 60)
print(f"Status: {result['status']}")
print(f"Rows Added: {result['rows_added']}")
print(f"Rows Updated: {result['rows_updated']}")
print(f"Rows Removed: {result['rows_removed']}")
print(f"Error Rows: {result.get('error_rows', 0)}")
print(f"Completion Ratio: {result.get('completion_ratio', 1.0) * 100:.1f}%")

if result.get('error_message'):
    print(f"⚠️ Error Message: {result['error_message']}")

print("=" * 60)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify Data in Destination
# MAGIC
# MAGIC You can now verify the data was synced to your destination:
# MAGIC - Salesforce: Check Leads/Contacts/Accounts
# MAGIC - HubSpot: Check Contacts
# MAGIC - Google Sheets: Open the sheet
# MAGIC - etc.
