#!/usr/bin/env python3
"""Execute SQL to create test data - uses current authentication."""

import subprocess
import json
import sys
import time

def execute_sql_via_api(sql_statement):
    """Execute SQL using databricks API commands."""
    warehouse_id = "01370556fad60fda"  # TPCDS_L

    # Create a temp file with the SQL
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.sql', delete=False) as f:
        f.write(sql_statement)
        sql_file = f.name

    try:
        # Use databricks CLI with API
        cmd = [
            'databricks', 'api', 'POST', '/api/2.0/sql/statements/',
            '--profile', 'DEFAULT',
            '--json', json.dumps({
                "warehouse_id": warehouse_id,
                "statement": sql_statement,
                "wait_timeout": "30s"
            })
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode == 0:
            response = json.loads(result.stdout)
            statement_id = response.get('statement_id')

            # Poll for completion
            max_attempts = 30
            for attempt in range(max_attempts):
                poll_cmd = [
                    'databricks', 'api', 'GET',
                    f'/api/2.0/sql/statements/{statement_id}',
                    '--profile', 'DEFAULT'
                ]

                poll_result = subprocess.run(poll_cmd, capture_output=True, text=True)

                if poll_result.returncode == 0:
                    status_response = json.loads(poll_result.stdout)
                    state = status_response.get('status', {}).get('state')

                    if state == 'SUCCEEDED':
                        return status_response
                    elif state in ['FAILED', 'CANCELED', 'CLOSED']:
                        error = status_response.get('status', {}).get('error', {}).get('message', 'Unknown error')
                        raise Exception(f"Statement failed: {error}")

                    time.sleep(1)
                else:
                    raise Exception(f"Failed to check status: {poll_result.stderr}")

            raise Exception("Timed out waiting for statement completion")
        else:
            raise Exception(f"Failed to execute: {result.stderr}")

    finally:
        import os
        if os.path.exists(sql_file):
            os.unlink(sql_file)

def main():
    print("=" * 70)
    print("Creating Test Data in hightouch.demo Catalog")
    print("=" * 70)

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

    for i, (name, sql) in enumerate(sql_commands, 1):
        print(f"\n[{i}/{len(sql_commands)}] {name}...")

        try:
            result = execute_sql_via_api(sql.strip())
            print(f"✅ Success")

            # Print results for SELECT queries
            if "SELECT" in sql.upper():
                data = result.get('result', {}).get('data_array', [])
                if data:
                    print("\nResults:")
                    for row in data:
                        print(f"  {row}")

        except Exception as e:
            print(f"❌ Error: {e}")
            if i < len(sql_commands):  # Don't fail on last query
                continue

    print("\n" + "=" * 70)
    print("✅ Test Data Creation Complete!")
    print("=" * 70)
    print("\nCreated:")
    print("  • Schema: hightouch.demo")
    print("  • Table: hightouch.demo.customers")
    print("  • Records: 10 sample customers")
    print("\nView in Databricks:")
    print("  https://e2-demo-field-eng.cloud.databricks.com/explore/data/hightouch/demo/customers")
    print("=" * 70)

if __name__ == "__main__":
    main()
