# Auto-Discovery Feature: Sync ID Resolution

## Overview

The Hightouch Databricks plugin now automatically discovers and triggers syncs based on the table you're processing - **no need to manually specify sync_id**!

## How It Works

### Before (Manual sync_id)
```python
# Had to manually provide sync_id
databricks jobs run-now 51327366278345 \
  --param sync_id=12345 \
  --param full_resync=false
```

### After (Auto-Discovery)
```python
# Just run it - sync_id automatically discovered!
databricks jobs run-now 51327366278345 \
  --param full_resync=false
```

## What Happens Behind the Scenes

When Task 2 (trigger_sync) runs:

1. **Gets processed table** from Task 1 (e.g., `hightouch.demo.customers_processed`)

2. **Queries Hightouch API** to list all syncs in your workspace

3. **Filters syncs** by checking if the table name appears in:
   - Model name
   - Model query/SQL
   - Table configuration

4. **Auto-triggers the sync**:
   - If 1 sync found → Uses it automatically ✅
   - If multiple syncs found → Uses first one, logs others ⚠️
   - If no syncs found → Provides helpful error with instructions ❌

## Example Output

### Single Sync Found
```
============================================================
Auto-discovering Hightouch syncs for table...
============================================================
✅ Found 1 sync for table 'hightouch.demo.customers_processed':
   Sync ID: 12345
============================================================

Triggering Hightouch sync: 12345
============================================================
```

### Multiple Syncs Found
```
============================================================
Auto-discovering Hightouch syncs for table...
============================================================
⚠️  Found 3 syncs for table 'hightouch.demo.customers':
   👉 USING Sync ID: 12345
      Sync ID: 67890
      Sync ID: 11111

ℹ️  Using first sync. To trigger a different sync, provide sync_id parameter.
============================================================
```

### No Syncs Found
```
❌ Error: No Hightouch syncs found for table: hightouch.demo.customers_processed

Please either:
  1. Create a sync in Hightouch UI for this table, OR
  2. Provide sync_id parameter explicitly
```

## Manual Override (Still Supported)

You can still provide sync_id explicitly if you want to:

```bash
# Explicitly specify sync_id (bypasses auto-discovery)
databricks jobs run-now 51327366278345 \
  --param sync_id=67890 \
  --param full_resync=false
```

This is useful when:
- Multiple syncs exist and you want a specific one
- Table name doesn't match sync configuration
- Testing a specific sync

## API Methods Added

### `client.list_syncs(limit=100)`
```python
from hightouch_databricks_plugin import HightouchClient

client = HightouchClient(conn_id="hightouch")
syncs = client.list_syncs()

for sync in syncs:
    print(f"{sync['id']}: {sync['name']}")
```

### `client.find_syncs_for_table(table_name)`
```python
# Find all syncs configured for a specific table
sync_ids = client.find_syncs_for_table("hightouch.demo.customers")
# Returns: ["12345", "67890"]
```

## Workflow Changes

### Updated Job Parameters

The `sync_id` parameter is now **optional**:

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `sync_id` | ❌ No | `""` | Hightouch sync ID (auto-discovered if not provided) |
| `full_resync` | ❌ No | `"false"` | Full resync vs incremental |

### Task 2: trigger_sync Behavior

```
┌──────────────────────────────────────────────┐
│  sync_id parameter provided?                 │
└─────────┬────────────────────────────────────┘
          │
      ┌───┴───┐
      │  Yes  │─────> Use provided sync_id
      └───────┘
          │
      ┌───┴───┐
      │   No  │─────> Auto-discover sync_id:
      └───┬───┘       1. Get table from Task 1
          │           2. Query Hightouch API
          │           3. Find matching syncs
          │           4. Use first match
          ▼
    Trigger sync
```

## Benefits

✅ **Simpler UX** - No need to copy/paste sync IDs from Hightouch UI
✅ **Less error-prone** - Can't accidentally use wrong sync_id
✅ **Faster setup** - Just create sync in Hightouch, workflow handles the rest
✅ **Backward compatible** - Still supports manual sync_id if needed
✅ **Better error messages** - Clear instructions when syncs not found

## Real-World Usage

### Scenario 1: Single Sync Per Table

Most common case - each table has one Hightouch sync:

```python
# Process data → Auto-discovers sync → Triggers it
# No configuration needed!
databricks jobs run-now 51327366278345
```

### Scenario 2: Multiple Syncs (e.g., different destinations)

Table syncs to multiple destinations (Salesforce, HubSpot, Google Ads):

```python
# Triggers first sync (e.g., Salesforce)
databricks jobs run-now 51327366278345

# To trigger specific sync (e.g., HubSpot):
databricks jobs run-now 51327366278345 --param sync_id=67890
```

### Scenario 3: Dynamic Table Names

If your process_data task outputs different tables dynamically:

```python
# Task 1 sets: processed_table = "hightouch.demo.orders_2024_Q1"
# Task 2 auto-discovers sync for that specific table
# Works automatically with any table!
```

## Migration Guide

If you're upgrading from the previous version:

### Old Way
```yaml
parameters:
  - name: sync_id
    default: "12345"  # Hard-coded sync ID
```

### New Way (Recommended)
```yaml
parameters:
  - name: sync_id
    default: ""  # Empty - will auto-discover
```

### New Way (With Override)
```yaml
parameters:
  - name: sync_id
    default: ""  # Auto-discover by default, but can override
```

Your existing workflows continue to work - no breaking changes!

## Technical Details

### Matching Algorithm

The `find_syncs_for_table()` method checks these fields in each sync:

```python
model_config = sync.get("model", {})
model_name = model_config.get("name", "")      # e.g., "Customer Segments"
model_query = model_config.get("query", "")    # e.g., "SELECT * FROM hightouch.demo.customers"
model_table = model_config.get("table", "")    # e.g., "hightouch.demo.customers"

# Matches if table name appears in ANY of these fields (case-insensitive)
```

### API Calls

- **list_syncs()**: `GET /api/v1/syncs?limit=100`
- **No extra latency**: Only called when sync_id not provided

### Caching

Currently no caching - queries Hightouch API on each run. This ensures:
- Always uses latest sync configuration
- Detects newly created syncs immediately
- No stale cache issues

Future enhancement: Could add optional caching for high-frequency workflows.

## Examples

### Python Notebook
```python
from hightouch_databricks_plugin import HightouchClient

# Initialize client
client = HightouchClient(conn_id="hightouch")

# List all syncs
print("All syncs in workspace:")
for sync in client.list_syncs():
    print(f"  {sync['id']}: {sync['name']}")

# Find syncs for specific table
table = "hightouch.demo.customers"
sync_ids = client.find_syncs_for_table(table)

print(f"\nSyncs for {table}:")
for sync_id in sync_ids:
    sync = client.get_sync(sync_id)
    print(f"  {sync_id}: {sync['name']}")
```

### Workflow Task
```python
# In Task 2: trigger_hightouch_sync

# Get table from upstream task
processed_table = dbutils.jobs.taskValues.get(
    taskKey="process_data",
    key="processed_table"
)

# Auto-discover syncs
client = HightouchClient(conn_id="hightouch")
sync_ids = client.find_syncs_for_table(processed_table)

if sync_ids:
    sync_id = sync_ids[0]  # Use first match
    print(f"✅ Auto-discovered sync: {sync_id}")
else:
    raise ValueError(f"No syncs found for {processed_table}")
```

## Configuration

No configuration needed! Feature works out of the box.

Optional environment variables (for local testing):
- `HIGHTOUCH_API_KEY` - API key (in production, uses UC secrets)

## Troubleshooting

### Issue: "No syncs found for table X"

**Causes**:
1. Sync doesn't exist in Hightouch for that table
2. Table name doesn't match sync configuration
3. API key doesn't have access to the sync

**Solutions**:
```bash
# Option 1: Create sync in Hightouch UI for the table
# Option 2: Provide sync_id explicitly
databricks jobs run-now 51327366278345 --param sync_id=12345

# Option 3: Check sync configuration
from hightouch_databricks_plugin import HightouchClient
client = HightouchClient(conn_id="hightouch")
for sync in client.list_syncs():
    print(sync)  # Inspect model configuration
```

### Issue: Wrong sync triggered (multiple matches)

When multiple syncs match, the first one is used. To control this:

```bash
# Explicitly specify which sync to use
databricks jobs run-now 51327366278345 --param sync_id=DESIRED_SYNC_ID
```

Or update Task 2 logic to pick based on criteria (e.g., destination type).

---

## Summary

The auto-discovery feature makes Hightouch integration **truly zero-config** for the common case:

1. Process data in Databricks
2. Workflow automatically finds and triggers the right Hightouch sync
3. No manual configuration needed!

**Updated Plugin Version**: 1.0.0 (with auto-discovery)
**Status**: ✅ Ready to use
**Breaking Changes**: None (fully backward compatible)
