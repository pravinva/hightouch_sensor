Write a methodology doc (markdown) for the Hightouch Sync Sensor Databricks Workflows plugin covering:

1. API surface decisions
   - Why sync_request_id not just sync_id for polling (sync_id returns latest run state which can be overwritten if a new run starts during polling — sync_request_id is stable)
   - Why warning is treated as success (Hightouch uses warning for partial syncs where some rows failed but the run completed — surfaced in logs, not a pipeline blocker)
   - What was excluded and why: sync creation/deletion (admin operations, not orchestration), schema management, audience management

2. How to extend this pattern for a new reverse ETL sensor (e.g. Census)
   - Census has near-identical polling pattern: trigger sync run, poll run_id until terminal
   - Show the abstract base class or interface that both would share

3. Secret management: UC Connection for production, env var fallback for local dev

4. How to register trigger_hightouch_sync as a Genie Code skill with example natural language invocation

5. Data activation pipeline pattern: why Fivetran ingest sensor + Hightouch sync sensor together in one Workflow is architecturally significant (single orchestration plane, formal dependency, cost-efficient deferrable compute)

6. Known limitations: Hightouch free tier rate limits, warning state ambiguity, sync_request_id must be passed between tasks via task values
