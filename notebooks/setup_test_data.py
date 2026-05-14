# Databricks notebook source
# MAGIC %md
# MAGIC # Setup Test Data for Hightouch Sync
# MAGIC
# MAGIC This notebook creates sample customer data in the `hightouch` catalog for testing the Hightouch Databricks plugin.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create schema if it doesn't exist
# MAGIC CREATE SCHEMA IF NOT EXISTS hightouch.demo
# MAGIC COMMENT 'Demo schema for Hightouch reverse ETL testing';

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create customers table
# MAGIC CREATE OR REPLACE TABLE hightouch.demo.customers (
# MAGIC   customer_id STRING,
# MAGIC   email STRING,
# MAGIC   first_name STRING,
# MAGIC   last_name STRING,
# MAGIC   company STRING,
# MAGIC   title STRING,
# MAGIC   created_at TIMESTAMP,
# MAGIC   updated_at TIMESTAMP,
# MAGIC   lifetime_value DECIMAL(10,2),
# MAGIC   segment STRING
# MAGIC )
# MAGIC COMMENT 'Sample customer data for Hightouch sync testing';

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Insert sample data
# MAGIC INSERT INTO hightouch.demo.customers VALUES
# MAGIC   ('cust_001', 'john.doe@example.com', 'John', 'Doe', 'Acme Corp', 'VP of Sales', current_timestamp(), current_timestamp(), 50000.00, 'enterprise'),
# MAGIC   ('cust_002', 'jane.smith@demo.com', 'Jane', 'Smith', 'TechStart Inc', 'CTO', current_timestamp(), current_timestamp(), 75000.00, 'enterprise'),
# MAGIC   ('cust_003', 'bob.wilson@startup.io', 'Bob', 'Wilson', 'Startup Labs', 'Founder', current_timestamp(), current_timestamp(), 25000.00, 'growth'),
# MAGIC   ('cust_004', 'alice.brown@bigco.com', 'Alice', 'Brown', 'BigCo Industries', 'Director', current_timestamp(), current_timestamp(), 100000.00, 'enterprise'),
# MAGIC   ('cust_005', 'charlie.davis@shop.com', 'Charlie', 'Davis', 'Shop Online', 'Manager', current_timestamp(), current_timestamp(), 15000.00, 'smb'),
# MAGIC   ('cust_006', 'diana.prince@hero.org', 'Diana', 'Prince', 'Hero Inc', 'CEO', current_timestamp(), current_timestamp(), 200000.00, 'enterprise'),
# MAGIC   ('cust_007', 'bruce.wayne@wayne.com', 'Bruce', 'Wayne', 'Wayne Enterprises', 'Owner', current_timestamp(), current_timestamp(), 500000.00, 'enterprise'),
# MAGIC   ('cust_008', 'peter.parker@daily.com', 'Peter', 'Parker', 'Daily Bugle', 'Photographer', current_timestamp(), current_timestamp(), 5000.00, 'smb'),
# MAGIC   ('cust_009', 'clark.kent@planet.com', 'Clark', 'Kent', 'Daily Planet', 'Reporter', current_timestamp(), current_timestamp(), 8000.00, 'smb'),
# MAGIC   ('cust_010', 'tony.stark@stark.com', 'Tony', 'Stark', 'Stark Industries', 'CEO', current_timestamp(), current_timestamp(), 1000000.00, 'enterprise');

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify data
# MAGIC SELECT
# MAGIC   segment,
# MAGIC   COUNT(*) as customer_count,
# MAGIC   SUM(lifetime_value) as total_ltv
# MAGIC FROM hightouch.demo.customers
# MAGIC GROUP BY segment
# MAGIC ORDER BY total_ltv DESC;

# COMMAND ----------

# Display sample records
display(spark.table("hightouch.demo.customers"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Test Data Summary
# MAGIC
# MAGIC Created:
# MAGIC - **Schema**: `hightouch.demo`
# MAGIC - **Table**: `hightouch.demo.customers`
# MAGIC - **Records**: 10 sample customers
# MAGIC - **Segments**: enterprise (5), growth (1), smb (4)
# MAGIC - **Total LTV**: $1,978,000
# MAGIC
# MAGIC This data is ready to be synced to Hightouch destinations (Salesforce, HubSpot, etc.)
