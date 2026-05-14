#!/bin/bash
# Create test data in hightouch.demo catalog

set -e

echo "========================================================================"
echo "Creating Test Data in hightouch.demo Catalog"
echo "========================================================================"

# Get token
TOKEN=$(databricks auth token --profile DEFAULT 2>&1 | jq -r '.access_token')
HOST="https://e2-demo-field-eng.cloud.databricks.com"
WAREHOUSE_ID="01370556fad60fda"

execute_sql() {
    local description=$1
    local sql=$2

    echo ""
    echo "[$description]..."

    # Create request
    response=$(curl -s -X POST \
        "$HOST/api/2.0/sql/statements/" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d @- <<EOF
{
    "warehouse_id": "$WAREHOUSE_ID",
    "statement": "$sql",
    "wait_timeout": "30s"
}
EOF
)

    # Check status
    state=$(echo "$response" | jq -r '.status.state')

    if [ "$state" = "SUCCEEDED" ]; then
        echo "✅ Success"

        # Print results if SELECT
        if echo "$sql" | grep -q "SELECT"; then
            echo "$response" | jq -r '.result.data_array[]'
        fi
    else
        echo "❌ Error: $state"
        echo "$response" | jq '.'
    fi
}

# Execute SQL commands
execute_sql "Create Schema" "CREATE SCHEMA IF NOT EXISTS hightouch.demo COMMENT 'Demo schema for Hightouch reverse ETL testing'"

execute_sql "Create Table" "CREATE OR REPLACE TABLE hightouch.demo.customers (customer_id STRING, email STRING, first_name STRING, last_name STRING, company STRING, title STRING, created_at TIMESTAMP, updated_at TIMESTAMP, lifetime_value DECIMAL(10,2), segment STRING) COMMENT 'Sample customer data for Hightouch sync testing'"

execute_sql "Insert Data" "INSERT INTO hightouch.demo.customers VALUES ('cust_001', 'john.doe@example.com', 'John', 'Doe', 'Acme Corp', 'VP of Sales', current_timestamp(), current_timestamp(), 50000.00, 'enterprise'), ('cust_002', 'jane.smith@demo.com', 'Jane', 'Smith', 'TechStart Inc', 'CTO', current_timestamp(), current_timestamp(), 75000.00, 'enterprise'), ('cust_003', 'bob.wilson@startup.io', 'Bob', 'Wilson', 'Startup Labs', 'Founder', current_timestamp(), current_timestamp(), 25000.00, 'growth'), ('cust_004', 'alice.brown@bigco.com', 'Alice', 'Brown', 'BigCo Industries', 'Director', current_timestamp(), current_timestamp(), 100000.00, 'enterprise'), ('cust_005', 'charlie.davis@shop.com', 'Charlie', 'Davis', 'Shop Online', 'Manager', current_timestamp(), current_timestamp(), 15000.00, 'smb'), ('cust_006', 'diana.prince@hero.org', 'Diana', 'Prince', 'Hero Inc', 'CEO', current_timestamp(), current_timestamp(), 200000.00, 'enterprise'), ('cust_007', 'bruce.wayne@wayne.com', 'Bruce', 'Wayne', 'Wayne Enterprises', 'Owner', current_timestamp(), current_timestamp(), 500000.00, 'enterprise'), ('cust_008', 'peter.parker@daily.com', 'Peter', 'Parker', 'Daily Bugle', 'Photographer', current_timestamp(), current_timestamp(), 5000.00, 'smb'), ('cust_009', 'clark.kent@planet.com', 'Clark', 'Kent', 'Daily Planet', 'Reporter', current_timestamp(), current_timestamp(), 8000.00, 'smb'), ('cust_010', 'tony.stark@stark.com', 'Tony', 'Stark', 'Stark Industries', 'CEO', current_timestamp(), current_timestamp(), 1000000.00, 'enterprise')"

execute_sql "Verify Data" "SELECT segment, COUNT(*) as customer_count, SUM(lifetime_value) as total_ltv FROM hightouch.demo.customers GROUP BY segment ORDER BY total_ltv DESC"

echo ""
echo "========================================================================"
echo "✅ Test Data Creation Complete!"
echo "========================================================================"
echo ""
echo "Created:"
echo "  • Schema: hightouch.demo"
echo "  • Table: hightouch.demo.customers"
echo "  • Records: 10 sample customers"
echo ""
echo "View in Databricks:"
echo "  $HOST/explore/data/hightouch/demo/customers?o=1444828305810485"
echo "========================================================================"
