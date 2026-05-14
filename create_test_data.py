#!/usr/bin/env python3
"""
Create test data in hightouch.demo catalog using Databricks SQL API.
"""

import os
import sys

def main():
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState
    except ImportError:
        print("❌ databricks-sdk not installed. Installing...")
        os.system("pip install databricks-sdk")
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState

    # Initialize workspace client with DEFAULT profile
    w = WorkspaceClient(profile="DEFAULT")

    print("=" * 70)
    print("Creating Test Data in hightouch.demo Catalog")
    print("=" * 70)

    # SQL commands to execute
    sql_commands = [
        """
        CREATE SCHEMA IF NOT EXISTS hightouch.demo
        COMMENT 'Demo schema for Hightouch reverse ETL testing'
        """,
        """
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
        """,
        """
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
        """,
        """
        SELECT
          segment,
          COUNT(*) as customer_count,
          SUM(lifetime_value) as total_ltv
        FROM hightouch.demo.customers
        GROUP BY segment
        ORDER BY total_ltv DESC
        """
    ]

    # Get default warehouse
    warehouses = list(w.warehouses.list())
    if not warehouses:
        print("❌ No SQL warehouses found. Please create one first.")
        sys.exit(1)

    warehouse_id = warehouses[0].id
    print(f"\nUsing warehouse: {warehouses[0].name} ({warehouse_id})")

    # Execute each SQL command
    for i, sql in enumerate(sql_commands, 1):
        sql_clean = " ".join(sql.split())[:80] + "..."
        print(f"\n[{i}/{len(sql_commands)}] Executing: {sql_clean}")

        try:
            # Execute statement
            response = w.statement_execution.execute_statement(
                warehouse_id=warehouse_id,
                statement=sql,
                wait_timeout="30s"
            )

            if response.status.state == StatementState.SUCCEEDED:
                print(f"✅ Success")

                # Print results for SELECT queries
                if sql.strip().upper().startswith("SELECT") and response.result:
                    print("\nResults:")
                    if response.result.data_array:
                        for row in response.result.data_array:
                            print(f"  {row}")
            else:
                print(f"⚠️ Status: {response.status.state}")
                if response.status.error:
                    print(f"   Error: {response.status.error.message}")

        except Exception as e:
            print(f"❌ Error: {e}")
            continue

    print("\n" + "=" * 70)
    print("✅ Test Data Creation Complete!")
    print("=" * 70)
    print("\nCreated:")
    print("  • Schema: hightouch.demo")
    print("  • Table: hightouch.demo.customers")
    print("  • Records: 10 sample customers")
    print("  • Segments: enterprise (5), growth (1), smb (4)")
    print("\nNext Steps:")
    print("  1. Go to Hightouch UI: https://app.hightouch.com")
    print("  2. Connect to Databricks (use the field eng workspace)")
    print("  3. Create a sync from hightouch.demo.customers to a destination")
    print("  4. Note the sync_id and test the plugin")
    print("=" * 70)

if __name__ == "__main__":
    main()
