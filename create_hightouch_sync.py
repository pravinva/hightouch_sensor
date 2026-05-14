#!/usr/bin/env python3
"""Create a Hightouch sync via API for testing."""

import os
import sys
import json
import requests
import base64

# Get API key from environment or UC secrets
try:
    # Try local environment first
    import subprocess
    result = subprocess.run(
        ['databricks', 'secrets', 'get-secret', 'hightouch', 'api_key', '--profile', 'DEFAULT', '--output', 'json'],
        capture_output=True,
        text=True
    )
    api_key = json.loads(result.stdout).get('value')

    # Decode if base64 encoded
    try:
        decoded = base64.b64decode(api_key).decode('utf-8')
        # Check if it looks like a valid API key (UUID format)
        if '-' in decoded and len(decoded) == 36:
            api_key = decoded
            print("✅ Decoded base64-encoded API key")
    except:
        pass  # Not base64 encoded, use as-is

except Exception as e:
    print(f"Error getting API key: {e}")
    sys.exit(1)

BASE_URL = "https://api.hightouch.com/api/v1"
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

print("=" * 60)
print("Hightouch Sync Configuration via API")
print("=" * 60)
print()

# Step 1: List sources to find Databricks
print("Step 1: Finding Databricks source...")
response = requests.get(f"{BASE_URL}/sources", headers=headers)
if response.status_code != 200:
    print(f"❌ Failed to list sources: {response.status_code}")
    print(response.text)
    sys.exit(1)

sources_data = response.json()
if isinstance(sources_data, dict):
    sources = sources_data.get('data', [])
else:
    sources = sources_data

print(f"Found {len(sources)} sources")

databricks_source = None
for source in sources:
    if isinstance(source, dict):
        if 'databricks' in source.get('name', '').lower() or source.get('type') == 'databricks':
            databricks_source = source
            print(f"✅ Found Databricks source: {source.get('name')} (ID: {source.get('id')})")
            break

if not databricks_source:
    print("❌ No Databricks source found. Creating one...")
    # Try to create a source
    source_payload = {
        "name": "Databricks - e2-demo-field-eng",
        "type": "databricks",
        "configuration": {
            "host": "e2-demo-field-eng.cloud.databricks.com",
            "http_path": "/sql/1.0/warehouses/01370556fad60fda"
        }
    }
    response = requests.post(f"{BASE_URL}/sources", headers=headers, json=source_payload)
    if response.status_code in [200, 201]:
        databricks_source = response.json()
        print(f"✅ Created Databricks source: {databricks_source.get('id')}")
    else:
        print(f"❌ Could not create source: {response.status_code}")
        print(response.text)
        print("\nℹ️  You may need to create the Databricks source manually in Hightouch UI first")
        sys.exit(1)

source_id = databricks_source.get('id')
print()

# Step 2: Create a model (table reference)
print("Step 2: Creating model for table...")
model_payload = {
    "name": "Databricks Customers (Processed)",
    "source_id": source_id,
    "is_schema": False,
    "query_type": "table",
    "table": {
        "catalog": "hightouch",
        "schema": "demo",
        "table": "customers_processed"
    }
}

response = requests.post(f"{BASE_URL}/models", headers=headers, json=model_payload)
if response.status_code in [200, 201]:
    model = response.json()
    model_id = model.get('id')
    print(f"✅ Created model: {model.get('name')} (ID: {model_id})")
else:
    print(f"⚠️  Model creation returned: {response.status_code}")
    print(response.text)
    # Try to find existing model
    response = requests.get(f"{BASE_URL}/models?source_id={source_id}", headers=headers)
    if response.status_code == 200:
        models = response.json()
        for m in models:
            if 'customers' in m.get('name', '').lower():
                model_id = m.get('id')
                print(f"ℹ️  Using existing model: {m.get('name')} (ID: {model_id})")
                break
        else:
            print("❌ Could not create or find suitable model")
            sys.exit(1)
    else:
        print("❌ Could not list models")
        sys.exit(1)

print()

# Step 3: List destinations to find a test destination
print("Step 3: Finding test destination...")
response = requests.get(f"{BASE_URL}/destinations", headers=headers)
if response.status_code != 200:
    print(f"❌ Failed to list destinations: {response.status_code}")
    print(response.text)
    sys.exit(1)

destinations = response.json()
print(f"Found {len(destinations)} destinations")

test_destination = None
for dest in destinations:
    # Look for any destination we can use for testing
    test_destination = dest
    print(f"✅ Using destination: {dest.get('name')} (ID: {dest.get('id')}, Type: {dest.get('type')})")
    break

if not test_destination:
    print("❌ No destinations found. Please create a destination in Hightouch UI first")
    print("   (Any destination type is fine for testing - Webhook, HTTP, etc.)")
    sys.exit(1)

destination_id = test_destination.get('id')
print()

# Step 4: Create the sync
print("Step 4: Creating sync...")
sync_payload = {
    "model_id": model_id,
    "destination_id": destination_id,
    "configuration": {
        "mode": "upsert",
        "primary_key": "customer_id"
    },
    "schedule": {
        "type": "manual"  # Manual trigger only
    }
}

response = requests.post(f"{BASE_URL}/syncs", headers=headers, json=sync_payload)
if response.status_code in [200, 201]:
    sync = response.json()
    sync_id = sync.get('id')
    print(f"✅ Created sync!")
    print(f"   Sync ID: {sync_id}")
    print(f"   Sync URL: https://app.hightouch.com/syncs/{sync_id}")
    print()
    print("=" * 60)
    print("✅ SUCCESS - Sync configured!")
    print("=" * 60)
    print()
    print("You can now run the workflow:")
    print(f"  databricks jobs run-now 51327366278345 --profile DEFAULT")
    print()
    print("Or with explicit sync_id:")
    print(f"  databricks jobs run-now 51327366278345 --profile DEFAULT --param sync_id={sync_id}")
else:
    print(f"❌ Failed to create sync: {response.status_code}")
    print(response.text)
    sys.exit(1)
