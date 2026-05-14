#!/usr/bin/env python3
"""Test Hightouch API connection and list syncs."""

import requests
import json
import sys

API_KEY = "7d150353-f4cf-4254-b8bb-1ad4b8d14ee3"
BASE_URL = "https://api.hightouch.com/api/v1"

def test_api():
    print("=" * 70)
    print("Testing Hightouch API Connection")
    print("=" * 70)

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    # Test 1: List syncs
    print("\n[Test 1] Listing syncs...")
    try:
        response = requests.get(f"{BASE_URL}/syncs", headers=headers)
        response.raise_for_status()

        data = response.json()
        syncs = data.get("data", [])

        print(f"✅ API Connection Successful!")
        print(f"   Found {len(syncs)} sync(s)")

        if syncs:
            print("\n   Available Syncs:")
            for sync in syncs[:5]:  # Show first 5
                print(f"   - {sync.get('id')}: {sync.get('name', 'Unnamed')}")
                print(f"     Schedule: {sync.get('schedule', {}).get('type', 'manual')}")
                print(f"     Enabled: {sync.get('disabled', False) == False}")
        else:
            print("\n   ⚠️  No syncs configured yet")
            print("   To create a sync:")
            print("   1. Go to https://app.hightouch.com")
            print("   2. Connect Databricks as a source")
            print("   3. Create a sync from hightouch.demo.customers")

    except requests.exceptions.HTTPError as e:
        print(f"❌ API Error: {e}")
        print(f"   Response: {e.response.text}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Connection Error: {e}")
        sys.exit(1)

    # Test 2: List sources
    print("\n[Test 2] Listing sources...")
    try:
        response = requests.get(f"{BASE_URL}/sources", headers=headers)
        response.raise_for_status()

        data = response.json()
        sources = data.get("data", [])

        print(f"✅ Found {len(sources)} source(s)")

        if sources:
            print("\n   Available Sources:")
            for source in sources[:5]:
                print(f"   - {source.get('id')}: {source.get('name', 'Unnamed')}")
                print(f"     Type: {source.get('type', 'Unknown')}")

    except Exception as e:
        print(f"⚠️  Could not list sources: {e}")

    # Test 3: List destinations
    print("\n[Test 3] Listing destinations...")
    try:
        response = requests.get(f"{BASE_URL}/destinations", headers=headers)
        response.raise_for_status()

        data = response.json()
        destinations = data.get("data", [])

        print(f"✅ Found {len(destinations)} destination(s)")

        if destinations:
            print("\n   Available Destinations:")
            for dest in destinations[:5]:
                print(f"   - {dest.get('id')}: {dest.get('name', 'Unnamed')}")
                print(f"     Type: {dest.get('type', 'Unknown')}")

    except Exception as e:
        print(f"⚠️  Could not list destinations: {e}")

    print("\n" + "=" * 70)
    print("✅ Hightouch API Tests Complete!")
    print("=" * 70)

if __name__ == "__main__":
    test_api()
