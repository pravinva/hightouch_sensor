# Testing Guide: Hightouch Databricks Plugin

This guide provides step-by-step instructions for testing the Hightouch Databricks plugin in the **e2-demo-field-eng** workspace.

## Prerequisites

- Access to e2-demo-field-eng workspace: https://e2-demo-field-eng.cloud.databricks.com
- Hightouch account with API key: `7d150353-f4cf-4254-b8bb-1ad4b8d14ee3`
- Databricks CLI installed and authenticated

## Test Environment

- **Workspace**: e2-demo-field-eng.cloud.databricks.com
- **Catalog**: `hightouch`
- **Schema**: `hightouch.demo`
- **Profile**: `DEFAULT`

## Step 1: Create Test Data

### Option A: Using SQL Editor in Databricks UI

1. Go to https://e2-demo-field-eng.cloud.databricks.com/sql/editor
2. Select a SQL warehouse
3. Run the SQL from `setup_data.sql`:

```sql
-- Create schema
CREATE SCHEMA IF NOT EXISTS hightouch.demo
COMMENT 'Demo schema for Hightouch reverse ETL testing';

-- Create table
CREATE OR REPLACE TABLE hightouch.demo.customers (
  customer_id STRING,
  email STRING,
  first_name STRING,
  last_name STRING,
  company STRING,
  title STRING,
  created_at TIMESTAMP,
  updated_at TIMESTAMP,
  lifetime_value DECIMAL(10,2),
  segment STRING
)
COMMENT 'Sample customer data for Hightouch sync testing';

-- Insert 10 sample customers
INSERT INTO hightouch.demo.customers VALUES
  ('cust_001', 'john.doe@example.com', 'John', 'Doe', 'Acme Corp', 'VP of Sales', current_timestamp(), current_timestamp(), 50000.00, 'enterprise'),
  ('cust_002', 'jane.smith@demo.com', 'Jane', 'Smith', 'TechStart Inc', 'CTO', current_timestamp(), current_timestamp(), 75000.00, 'enterprise'),
  ('cust_003', 'bob.wilson@startup.io', 'Bob', 'Wilson', 'Startup Labs', 'Founder', current_timestamp(), current_timestamp(), 25000.00, 'growth'),
  ('cust_004', 'alice.brown@bigco.com', 'Alice', 'Brown', 'BigCo Industries', 'Director', current_timestamp(), current_timestamp(), 100000.00, 'enterprise'),
  ('cust_005', 'charlie.davis@shop.com', 'Charlie', 'Davis', 'Shop Online', 'Manager', current_timestamp(), current_timestamp(), 15000.00, 'smb'),
  ('cust_006', 'diana.prince@hero.org', 'Diana', 'Prince', 'Hero Inc', 'CEO', current_timestamp(), current_timestamp(), 200000.00, 'enterprise'),
  ('cust_007', 'bruce.wayne@wayne.com', 'Bruce', 'Wayne', 'Wayne Enterprises', 'Owner', current_timestamp(), current_timestamp(), 500000.00, 'enterprise'),
  ('cust_008', 'peter.parker@daily.com', 'Peter', 'Parker', 'Daily Bugle', 'Photographer', current_timestamp(), current_timestamp(), 5000.00, 'smb'),
  ('cust_009', 'clark.kent@planet.com', 'Clark', 'Kent', 'Daily Planet', 'Reporter', current_timestamp(), current_timestamp(), 8000.00, 'smb'),
  ('cust_010', 'tony.stark@stark.com', 'Tony', 'Stark', 'Stark Industries', 'CEO', current_timestamp(), current_timestamp(), 1000000.00, 'enterprise');

-- Verify data
SELECT * FROM hightouch.demo.customers LIMIT 10;
```

4. Verify 10 rows were created

### Option B: Using Databricks CLI

```bash
# Execute SQL via CLI (requires configured warehouse)
databricks sql execute \
  --warehouse-id <YOUR_WAREHOUSE_ID> \
  --profile DEFAULT \
  --file setup_data.sql
```

## Step 2: Configure Hightouch Sync

### 2.1 Connect Databricks to Hightouch

1. Go to https://app.hightouch.com/sources
2. Click **Add Source**
3. Select **Databricks**
4. Enter connection details:
   - **Host**: `e2-demo-field-eng.cloud.databricks.com`
   - **HTTP Path**: (get from SQL warehouse settings)
   - **Token**: (create personal access token)
   - **Catalog**: `hightouch`
   - **Schema**: `demo`

5. Test connection and save

### 2.2 Create a Destination

Choose one of these simple destinations for testing:

#### Option A: Google Sheets (Easiest)
1. Go to https://app.hightouch.com/destinations
2. Add **Google Sheets** destination
3. Authorize your Google account
4. Create a new sheet or select existing

#### Option B: Webhook (No External Service)
1. Go to https://app.hightouch.com/destinations
2. Add **Webhook** destination
3. Use webhook.site or requestbin.com for testing
4. Note the webhook URL

### 2.3 Create Sync

1. Go to https://app.hightouch.com/syncs
2. Click **Add Sync**
3. Configure:
   - **Source**: Select your Databricks source
   - **Model**: `SELECT * FROM hightouch.demo.customers`
   - **Destination**: Select your destination (Google Sheets or Webhook)
   - **Object**: Rows (for Sheets) or POST request (for Webhook)
   - **Mapping**:
     - Map `customer_id` to identifier field
     - Map `email`, `first_name`, `last_name`, `company`, etc.
4. Save sync
5. **Copy the sync_id** from URL: `https://app.hightouch.com/syncs/<sync_id>`

Example sync_id: `12345678`

## Step 3: Store API Key in Unity Catalog Secrets

### Using Databricks CLI

```bash
# Create secret scope
databricks secrets create-scope hightouch --profile DEFAULT

# Store API key (will prompt for value)
databricks secrets put-secret hightouch api_key --profile DEFAULT
# When prompted, paste: 7d150353-f4cf-4254-b8bb-1ad4b8d14ee3

# Verify (won't show value, just confirms it exists)
databricks secrets list --scope hightouch --profile DEFAULT
```

### Using Databricks UI

1. Go to https://e2-demo-field-eng.cloud.databricks.com/#secrets
2. Click **Create Secret Scope**
3. Name: `hightouch`
4. Add secret:
   - Key: `api_key`
   - Value: `7d150353-f4cf-4254-b8bb-1ad4b8d14ee3`

## Step 4: Upload Plugin to Workspace

### Build and Upload Wheel

```bash
# In the hightouch repo directory
cd /Users/pravin.varma/Documents/Demo/hightouch

# Build wheel (already done, file exists in dist/)
python setup.py bdist_wheel

# Upload to Databricks workspace
databricks fs cp \
  dist/hightouch_databricks_plugin-1.0.0-py3-none-any.whl \
  dbfs:/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl \
  --profile DEFAULT --overwrite
```

## Step 5: Test Plugin with Notebook

### 5.1 Create Test Notebook

1. Go to https://e2-demo-field-eng.cloud.databricks.com/workspace
2. Create new notebook: **Test Hightouch Plugin**
3. Paste the following code:

```python
# Cell 1: Install plugin
%pip install /dbfs/FileStore/wheels/hightouch_databricks_plugin-1.0.0-py3-none-any.whl

# Cell 2: Restart Python
dbutils.library.restartPython()

# Cell 3: Import and configure
from hightouch_databricks_plugin import trigger_hightouch_sync, HightouchSyncSensor, get_hightouch_sync_result
import time

# REPLACE WITH YOUR SYNC_ID FROM STEP 2.3
SYNC_ID = "YOUR_SYNC_ID_HERE"

# Cell 4: Trigger sync
print(f"Triggering Hightouch sync: {SYNC_ID}")
sync_request_id = trigger_hightouch_sync(
    conn_id="hightouch",  # Uses UC secrets: hightouch.api_key
    sync_id=SYNC_ID,
    full_resync=False
)
print(f"✅ Sync triggered!")
print(f"Sync Request ID: {sync_request_id}")

# Cell 5: Poll for completion
sensor = HightouchSyncSensor(
    conn_id="hightouch",
    sync_id=SYNC_ID,
    sync_request_id=sync_request_id
)

print(f"\nPolling sync status...")
print("=" * 60)

max_attempts = 20
for attempt in range(1, max_attempts + 1):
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

# Cell 6: Get results
result_json = get_hightouch_sync_result(
    conn_id="hightouch",
    sync_id=SYNC_ID,
    sync_request_id=sync_request_id
)

import json
result = json.loads(result_json)

print("\n" + "=" * 60)
print("Sync Results")
print("=" * 60)
print(f"Status: {result['status']}")
print(f"Rows Added: {result['rows_added']}")
print(f"Rows Updated: {result['rows_updated']}")
print(f"Rows Removed: {result['rows_removed']}")
print(f"Error Rows: {result.get('error_rows', 0)}")
print(f"Completion Ratio: {result.get('completion_ratio', 1.0) * 100:.1f}%")
print("=" * 60)
```

4. Run all cells
5. Verify sync completes successfully

## Step 6: Test with Databricks Workflow (Optional)

### Deploy Workflow Using DAB

```bash
# In the hightouch repo
cd /Users/pravin.varma/Documents/Demo/hightouch

# Update databricks.yml with your sync_id
# Edit the file and replace "YOUR_SYNC_ID_HERE" with actual sync_id

# Deploy bundle
databricks bundle deploy --profile DEFAULT

# Run the workflow
databricks bundle run setup_test_data --profile DEFAULT
```

## Expected Results

After successful testing, you should see:

1. **Test Data**: 10 rows in `hightouch.demo.customers`
2. **Hightouch Sync**: Data visible in destination (Google Sheets or webhook logs)
3. **Plugin Output**:
   - Sync request ID returned
   - Sensor polls status until completion
   - Final results show rows_added: 10
4. **Databricks Workflow** (if tested):
   - All tasks complete successfully
   - Logs show deferrable execution (compute released during wait)

## Troubleshooting

### Error: "API key not found"
- Verify UC secret exists: `databricks secrets list --scope hightouch --profile DEFAULT`
- Check secret name is exactly `api_key`

### Error: "Sync not found"
- Verify sync_id is correct (check Hightouch URL)
- Ensure API key has access to the sync

### Error: "Cannot connect to Databricks"
- Verify Hightouch source is connected
- Check token/credentials in Hightouch UI

### Error: "Rate limit exceeded (429)"
- Increase polling interval to 60s on free tier
- Wait a few minutes and retry

## Next Steps

After successful testing:

1. **Production Deployment**:
   - Create production workflows with real syncs
   - Set up scheduled runs
   - Configure monitoring and alerts

2. **Scale Testing**:
   - Test with larger datasets (1M+ rows)
   - Test multiple syncs in parallel
   - Monitor cost savings vs polling approach

3. **Integration**:
   - Add to existing data pipelines
   - Chain with DLT transformations
   - Implement data activation patterns

## Support

For issues or questions:
- Check [docs/METHODOLOGY.md](docs/METHODOLOGY.md) for design decisions
- Review [docs/MIGRATION_GUIDE.md](docs/MIGRATION_GUIDE.md) for migration scenarios
- Open an issue on GitHub
