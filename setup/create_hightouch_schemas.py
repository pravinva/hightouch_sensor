# Databricks notebook source
# MAGIC %md
# MAGIC # Create Hightouch Lightning Engine Schemas
# MAGIC
# MAGIC This notebook creates the required schemas for Hightouch's Lightning sync engine.
# MAGIC These schemas store tracking data for change data capture (CDC) - they don't touch your business data.

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE SCHEMA IF NOT EXISTS hightouch.hightouch_planner

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE SCHEMA IF NOT EXISTS hightouch.hightouch_audit

# COMMAND ----------

# MAGIC %sql
# MAGIC GRANT ALL PRIVILEGES ON SCHEMA hightouch.hightouch_planner TO `pravin.varma@databricks.com`

# COMMAND ----------

# MAGIC %sql
# MAGIC GRANT ALL PRIVILEGES ON SCHEMA hightouch.hightouch_audit TO `pravin.varma@databricks.com`

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify schemas were created
# MAGIC SHOW SCHEMAS IN hightouch

# COMMAND ----------

print("✅ Hightouch schemas created successfully!")
print("✅ Permissions granted")
print("\nYou can now go back to Hightouch and retry the connection test.")
