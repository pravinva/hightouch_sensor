# Databricks notebook source
# MAGIC %md
# MAGIC # Task 1: Process Data
# MAGIC
# MAGIC This notebook represents your data processing step.
# MAGIC In a real workflow, this would be your ETL/transformation logic.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Example: Update customer segments based on lifetime value

# COMMAND ----------

from pyspark.sql import functions as F

# Read current customer data
customers_df = spark.table("hightouch.demo.customers")

print(f"Processing {customers_df.count()} customers...")

# COMMAND ----------

# Example transformation: Recalculate segments based on LTV thresholds
processed_df = customers_df.withColumn(
    "segment",
    F.when(F.col("lifetime_value") >= 100000, "enterprise")
     .when(F.col("lifetime_value") >= 20000, "growth")
     .otherwise("smb")
).withColumn(
    "updated_at",
    F.current_timestamp()
)

# COMMAND ----------

# Write back to table (or create a new one)
processed_df.write \
    .mode("overwrite") \
    .saveAsTable("hightouch.demo.customers_processed")

print("✅ Data processing complete!")
print(f"   Processed {processed_df.count()} rows")
print(f"   Output table: hightouch.demo.customers_processed")

# COMMAND ----------

# Display summary
summary_df = processed_df.groupBy("segment") \
    .agg(
        F.count("*").alias("customer_count"),
        F.sum("lifetime_value").alias("total_ltv"),
        F.avg("lifetime_value").alias("avg_ltv")
    ) \
    .orderBy(F.desc("total_ltv"))

display(summary_df)

# COMMAND ----------

# Store table name for next task
dbutils.jobs.taskValues.set(key="processed_table", value="hightouch.demo.customers_processed")
dbutils.jobs.taskValues.set(key="row_count", value=str(processed_df.count()))

print("\n✅ Task values set for downstream tasks:")
print(f"   processed_table: hightouch.demo.customers_processed")
print(f"   row_count: {processed_df.count()}")
