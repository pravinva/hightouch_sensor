Write a migration doc covering two before/after scenarios:

1. DIY notebook polling -> Databricks Workflows
   Before: A Databricks notebook that calls the Hightouch API in a while loop with time.sleep(), 
   polling sync status until complete. Common pattern in customer environments with no formal sensor.
   After: trigger_hightouch_sync function task -> HightouchSyncSensor task -> get_hightouch_sync_result function task.
   Show side-by-side: the polling notebook code vs the Workflow YAML definition.
   Highlight: deferrable execution releases compute during waits ($0.04/day vs holding a cluster).

2. Fivetran ingest -> Hightouch reverse ETL pipeline on Databricks Workflows
   Before: Two separate orchestration systems — Fivetran UI schedules ingest, Hightouch UI schedules sync independently, no formal dependency between them.
   After: Single Databricks Workflow — FivetranSyncSensor (ingest complete) -> DLT pipeline task -> trigger_hightouch_sync -> HightouchSyncSensor (sync complete).
   This is the "data activation pipeline" pattern: ingest, transform, activate — all in one orchestrated workflow.

Include a mapping table: while loop polling -> Sensor, time.sleep() -> deferrable suspension, manual job_id tracking -> task values.
