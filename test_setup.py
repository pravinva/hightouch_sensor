#!/usr/bin/env python3
"""Setup test data using databricks-sql-connector."""

import sys
import os

# Try to use databricks-sdk first
try:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementState
    use_sdk = True
except ImportError:
    use_sdk = False

# Fallback to requests
import requests
import json
import time

def execute_sql_via_api(warehouse_id, sql_statement, host, token):
    """Execute SQL statement via Databricks SQL API."""
    url = f"{host}/api/2.0/sql/statements/"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    data = {
        "warehouse_id": warehouse_id,
        "statement": sql_statement,
        "wait_timeout": "30s"
    }

    response = requests.post(url, headers=headers, json=data)

    if response.status_code == 200:
        result = response.json()
        statement_id = result.get("statement_id")

        # Poll for completion
        while True:
            status_url = f"{host}/api/2.0/sql/statements/{statement_id}"
            status_response = requests.get(status_url, headers=headers)

            if status_response.status_code == 200:
                status_result = status_response.json()
                state = status_result.get("status", {}).get("state")

                if state == "SUCCEEDED":
                    return status_result
                elif state in ["FAILED", "CANCELED", "CLOSED"]:
                    error = status_result.get("status", {}).get("error", {}).get("message", "Unknown error")
                    raise Exception(f"Statement failed: {error}")

                time.sleep(1)
            else:
                raise Exception(f"Failed to check status: {status_response.text}")
    else:
        raise Exception(f"Failed to execute: {response.text}")

def main():
    # Get credentials from databricks config
    import configparser
    config = configparser.ConfigParser()
    config.read(os.path.expanduser("~/.databrickscfg"))

    host = config.get("DEFAULT", "host")

    # Try to get token
    if config.has_option("DEFAULT", "token"):
        token = config.get("DEFAULT", "token")
    else:
        # Try to get token via CLI
        import subprocess
        try:
            result = subprocess.run(
                ["databricks", "auth", "token", "--host", host],
                capture_output=True,
                text=True,
                check=True
            )
            token_data = json.loads(result.stdout)
            token = token_data.get("access_token")
        except Exception as e:
            print(f"❌ Could not get token: {e}")
            print("Please set a token in ~/.databrickscfg or run: databricks auth login --profile DEFAULT")
            sys.exit(1)

    warehouse_id = "01370556fad60fda"  # TPCDS_L warehouse

    print("=" * 70)
    print("Creating Test Data in hightouch.demo Catalog")
    print("=" * 70)
    print(f"Host: {host}")
    print(f"Warehouse: {warehouse_id}")

    # SQL commands
    sql_commands = [
        ("Create Schema", """
        CREATE SCHEMA IF NOT EXISTS hightouch.demo
        COMMENT 'Demo schema for Hightouch reverse ETL testing'
        """),

        ("Create Table", """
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
        COMMENT 'Sample customer data for Hightouch sync testing'
        """),

        ("Insert Data", """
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
          ('cust_010', 'tony.stark@stark.com', 'Tony', 'Stark', 'Stark Industries', 'CEO', current_timestamp(), current_timestamp(), 1000000.00, 'enterprise')
        """),

        ("Verify Data", """
        SELECT
          segment,
          COUNT(*) as customer_count,
          SUM(lifetime_value) as total_ltv
        FROM hightouch.demo.customers
        GROUP BY segment
        ORDER BY total_ltv DESC
        """)
    ]

    # Execute each command
    for i, (name, sql) in enumerate(sql_commands, 1):
        print(f"\n[{i}/{len(sql_commands)}] {name}...")

        try:
            result = execute_sql_via_api(warehouse_id, sql.strip(), host, token)
            print(f"✅ Success")

            # Print results for SELECT queries
            if "SELECT" in sql.upper() and result.get("result"):
                manifest = result.get("result", {}).get("data_array", [])
                if manifest:
                    print("\nResults:")
                    for row in manifest:
                        print(f"  {row}")

        except Exception as e:
            print(f"❌ Error: {e}")
            if i < 3:  # Don't fail on verify query
                sys.exit(1)

    print("\n" + "=" * 70)
    print("✅ Test Data Creation Complete!")
    print("=" * 70)
    print("\nCreated:")
    print("  • Schema: hightouch.demo")
    print("  • Table: hightouch.demo.customers")
    print("  • Records: 10 sample customers")
    print("\nNext: Configure Hightouch sync at https://app.hightouch.com")
    print("=" * 70)

if __name__ == "__main__":
    main()
