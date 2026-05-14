# Hightouch Connection Setup Guide

**Complete Step-by-Step Instructions**

---

## Overview

This guide walks you through configuring the Hightouch connection for your Databricks workflow. After completing these steps, your workflow will automatically discover and trigger Hightouch syncs.

**Time Required**: ~15 minutes
**Prerequisites**: Hightouch account (free trial available)

---

## Step 1: Get Your Hightouch API Key

### 1.1 Login to Hightouch
1. Go to https://app.hightouch.com
2. Login with your credentials (or sign up for free trial)
   - Your email: pravin.varmadbrx@gmail.com

### 1.2 Generate API Key
1. Click on your profile icon (bottom left)
2. Select **"Settings"**
3. Navigate to **"API Keys"** in the left sidebar
   - Direct link: https://app.hightouch.com/settings/api-keys
4. Click **"Create API Key"**
5. Give it a name: `Databricks Workflow Integration`
6. Set permissions:
   - **Read**: All resources ✅
   - **Write**: Syncs ✅ (needed to trigger syncs)
7. Click **"Create"**
8. **IMPORTANT**: Copy the API key immediately (you won't see it again!)
   - It will look like: `ht_abc123...`

---

## Step 2: Store API Key in Unity Catalog Secrets

### 2.1 Update UC Secret (Command Line)

Run this command in your terminal:

```bash
databricks secrets put --scope hightouch --key api_key --profile DEFAULT
```

When prompted, paste your Hightouch API key and press Enter.

### 2.2 Verify Secret is Set

```bash
# Check that secret exists (won't show value, just confirms it exists)
databricks secrets list --scope hightouch --profile DEFAULT

# Should show:
# Key name    Last updated
# api_key     <timestamp>
```

---

## Step 3: Configure Databricks Source in Hightouch

### 3.1 Add Databricks as a Source
1. In Hightouch, click **"Sources"** in the left sidebar
2. Click **"Add source"**
3. Search for and select **"Databricks"**

### 3.2 Configure Connection
Enter these details:

| Field | Value |
|-------|-------|
| **Source Name** | `Databricks - e2-demo-field-eng` |
| **Server Hostname** | `e2-demo-field-eng.cloud.databricks.com` |
| **HTTP Path** | `/sql/1.0/warehouses/01370556fad60fda` |
| **Catalog** | `hightouch` |
| **Authentication** | Personal Access Token |

### 3.3 Get Databricks Access Token
You need a Databricks personal access token:

**Option A: Use Existing Token (if you have one)**
```bash
# If you have a token, paste it in Hightouch
```

**Option B: Create New Token**
1. Go to your Databricks workspace: https://e2-demo-field-eng.cloud.databricks.com
2. Click your profile icon → **"Settings"**
3. Select **"Developer"** → **"Access tokens"**
4. Click **"Generate new token"**
5. Give it a name: `Hightouch Integration`
6. Set lifetime: 90 days (or longer)
7. Click **"Generate"**
8. **Copy the token** (you won't see it again!)

### 3.4 Complete Connection
1. Paste the Databricks token in Hightouch
2. Click **"Test connection"**
3. If successful, click **"Create source"**

---

## Step 4: Create a Hightouch Sync

### 4.1 Create a Model (Data Source)
1. In Hightouch, click **"Models"** → **"Add model"**
2. Select source: **"Databricks - e2-demo-field-eng"**
3. Choose model type: **"Table"**
4. Enter table details:
   - **Catalog**: `hightouch`
   - **Schema**: `demo`
   - **Table**: `customers_processed`
5. Give it a name: `Databricks Customers (Processed)`
6. Click **"Create model"**

### 4.2 Preview Data (Optional but Recommended)
1. Click **"Preview"** to see your data
2. Verify you see the customer records with:
   - `customer_id`
   - `customer_name`
   - `email`
   - `processed_at`

### 4.3 Create the Sync
1. Click **"Syncs"** → **"Add sync"**
2. Select model: **"Databricks Customers (Processed)"**
3. Choose a destination (examples below)

**Option A: Test with Webhook (Easiest for Testing)**
- Destination: **"Webhook"**
- URL: `https://webhook.site/<your-unique-id>` (get from webhook.site)
- Method: POST
- This lets you see the data being sent

**Option B: Real Destination (Salesforce, HubSpot, etc.)**
- Select your actual destination
- Configure field mappings as needed
- Use `customer_id` as the primary key

### 4.4 Configure Sync Settings
| Setting | Value |
|---------|-------|
| **Sync mode** | Upsert |
| **Primary key** | `customer_id` |
| **Schedule** | Manual (we'll trigger from Databricks) |

### 4.5 Save and Note Sync ID
1. Click **"Create sync"**
2. You'll be redirected to the sync page
3. **Note the Sync ID** from the URL:
   - URL looks like: `https://app.hightouch.com/syncs/12345`
   - Sync ID is: `12345`
4. **OPTIONAL**: The workflow will auto-discover this, but you can provide it explicitly if needed

---

## Step 5: Test the Workflow

### 5.1 Run with Auto-Discovery (Recommended)

The workflow will automatically find the sync you just created:

```bash
# Run the workflow
databricks jobs run-now 51327366278345 --profile DEFAULT --output json | jq -r '"Run ID: \(.run_id)\nURL: https://e2-demo-field-eng.cloud.databricks.com/?o=1444828305810485#job/51327366278345/run/\(.run_id)"'
```

### 5.2 Run with Explicit Sync ID (Optional)

If you prefer to specify the sync ID:

```bash
databricks jobs run-now 51327366278345 \
  --profile DEFAULT \
  --param sync_id=YOUR_SYNC_ID \
  --param full_resync=false
```

### 5.3 Monitor the Run

**Option A: Web UI**
1. Go to https://e2-demo-field-eng.cloud.databricks.com/jobs/51327366278345
2. Click on the latest run
3. Watch tasks execute:
   - ✅ Task 1: Process data
   - ✅ Task 2: Trigger sync (auto-discovery!)
   - ✅ Task 3: Wait for sync
   - ✅ Task 4: Get results

**Option B: Command Line**
```bash
# Get the run ID from the previous command output
RUN_ID=<your_run_id>

# Check status
databricks jobs get-run $RUN_ID --profile DEFAULT --output json | jq -r '.state.life_cycle_state'

# View logs for specific task
databricks jobs get-run-output <task_run_id> --profile DEFAULT
```

---

## Step 6: Verify Success

### 6.1 Check Databricks Workflow Output

The workflow should show:

```
Task 1: process_data
✅ Processed 10 rows in table: hightouch.demo.customers_processed

Task 2: trigger_sync
✅ Retrieved API key from UC secrets
✅ Auto-discovered sync for table 'hightouch.demo.customers_processed'
   Sync ID: 12345
✅ Triggered Hightouch sync successfully
   Sync Request ID: req_abc123

Task 3: wait_for_sync
✅ Sync completed successfully

Task 4: get_results
============================================================
Hightouch Sync Results
============================================================
Status: SUCCESS
Rows Added:    10
Rows Updated:  0
Rows Removed:  0
Error Rows:    0
Completion:    100.0%
============================================================
```

### 6.2 Check Hightouch UI

1. Go to your sync page: https://app.hightouch.com/syncs/<your_sync_id>
2. You should see a new run with status "Success"
3. Click on the run to see details:
   - Rows processed
   - Time taken
   - Any errors or warnings

### 6.3 Check Destination (If Using Real Destination)

- **Salesforce**: Go to your Salesforce org and verify records were created/updated
- **HubSpot**: Check your contacts list
- **Webhook**: Check webhook.site for the POST request data

---

## Troubleshooting

### Issue: "Authentication error - Token is invalid"

**Cause**: API key in UC secrets is not valid

**Fix**:
1. Verify you copied the correct API key from Hightouch
2. Update the secret:
   ```bash
   databricks secrets put --scope hightouch --key api_key --profile DEFAULT
   ```

### Issue: "No Hightouch syncs found for table"

**Cause**: No sync configured for that specific table

**Fix**:
1. Verify sync exists in Hightouch UI
2. Verify the model uses table: `hightouch.demo.customers_processed`
3. OR provide sync_id explicitly:
   ```bash
   databricks jobs run-now 51327366278345 --profile DEFAULT --param sync_id=YOUR_SYNC_ID
   ```

### Issue: "Failed to connect to Databricks"

**Cause**: Databricks source not configured correctly in Hightouch

**Fix**:
1. Verify server hostname: `e2-demo-field-eng.cloud.databricks.com`
2. Verify HTTP path: `/sql/1.0/warehouses/01370556fad60fda`
3. Verify access token is valid (regenerate if needed)
4. Test connection in Hightouch UI

### Issue: Task fails with import error

**Cause**: Plugin not loaded in environment

**Fix**:
```bash
# Rebuild and sync plugin
cd /Users/pravin.varma/Documents/Demo/hightouch
python3 setup.py bdist_wheel
databricks bundle sync --profile DEFAULT
```

---

## Architecture Summary

Once configured, your workflow operates as follows:

```
┌─────────────────────────────────────────────────────────┐
│         Databricks Serverless Workflow                   │
│                                                          │
│  📊 Task 1: process_data                                │
│     Creates/updates: hightouch.demo.customers_processed │
│     Passes: processed_table, row_count                  │
│                          ↓                               │
│  🔍 Task 2: trigger_sync (AUTO-DISCOVERY)               │
│     1. Reads API key from UC secrets                    │
│     2. Queries Hightouch API for all syncs              │
│     3. Finds sync(s) matching the table                 │
│     4. Triggers sync via API                            │
│     Passes: sync_id, sync_request_id                    │
│                          ↓                               │
│  ⏱️  Task 3: wait_for_sync (DEFERRABLE)                 │
│     Polls Hightouch API every 30s                       │
│     Releases compute between polls (~99% cost savings)  │
│                          ↓                               │
│  ✅ Task 4: get_results                                  │
│     Retrieves and displays metrics:                     │
│     - Rows added/updated/removed                        │
│     - Success rate, completion %                        │
│     - Error messages if any                             │
└─────────────────────────────────────────────────────────┘
```

---

## Next Steps After Configuration

### Enable Scheduled Runs (Optional)

To run automatically every day at midnight:

```bash
databricks jobs update 51327366278345 \
  --json '{"schedule":{"quartz_cron_expression":"0 0 0 * * ?","timezone_id":"America/Los_Angeles","pause_status":"UNPAUSED"}}' \
  --profile DEFAULT
```

### Add More Tables

To sync additional tables:
1. Process data into another UC table (e.g., `hightouch.demo.orders_processed`)
2. Create a model in Hightouch for that table
3. Create a sync
4. Run workflow - it will auto-discover the new sync!

### Monitor at Scale

Add alerting based on task values:
```python
# In Task 4, task values are set for monitoring:
# - rows_added
# - rows_updated
# - error_rows
# - status

# Use these in downstream tasks or external monitoring
```

---

## Quick Reference

### Key URLs
- **Job**: https://e2-demo-field-eng.cloud.databricks.com/jobs/51327366278345
- **Hightouch App**: https://app.hightouch.com
- **Hightouch API Keys**: https://app.hightouch.com/settings/api-keys
- **Databricks Workspace**: https://e2-demo-field-eng.cloud.databricks.com

### Key Commands
```bash
# Run workflow with auto-discovery
databricks jobs run-now 51327366278345 --profile DEFAULT

# Run with explicit sync_id
databricks jobs run-now 51327366278345 --profile DEFAULT --param sync_id=12345

# Check latest run
RUN_ID=$(databricks jobs list-runs --job-id 51327366278345 --profile DEFAULT --output json --limit 1 | jq -r '.[0].run_id')
databricks jobs get-run $RUN_ID --profile DEFAULT

# Update API key
databricks secrets put --scope hightouch --key api_key --profile DEFAULT

# Rebuild and deploy plugin
python3 setup.py bdist_wheel && databricks bundle sync --profile DEFAULT
```

---

## Support

**Documentation**:
- `COMPLETE_SUMMARY.md` - Full project summary
- `AUTO_DISCOVERY.md` - Auto-discovery feature details
- `WORKFLOW_GUIDE.md` - Task-by-task documentation
- `MIGRATION_GUIDE.md` - Airflow → Databricks migration

**Hightouch Resources**:
- Docs: https://hightouch.com/docs
- API Reference: https://hightouch.com/docs/api-reference
- Support: support@hightouch.com

---

**Last Updated**: May 14, 2026
**Status**: Production-ready, awaiting Hightouch configuration
**Estimated Time to Complete Setup**: 15 minutes
