# Hightouch Reverse ETL Orchestrator

## Why this orchestrator is needed

Hightouch sync orchestration often starts as ad-hoc notebook polling loops or Airflow tasks. That works initially, but creates long-term issues:

- repeated trigger/poll/error logic in every pipeline
- compute waste while waiting for external sync completion
- inconsistent failure handling and observability
- migration friction from legacy scheduler patterns

This repository provides a Databricks-native orchestration layer for Hightouch sync execution and completion monitoring.

## Solution overview

The implementation is packaged as a Databricks Asset Bundle with reusable primitives:

- **Functions** for triggering and querying Hightouch syncs
- **Sensor** for deferrable sync completion monitoring
- **Unity Catalog secrets integration** for API key management
- **Hackathon-ready Python Operator runtime compatibility**

## Repository structure

- `src/hightouch_databricks_plugin/`: core plugin package (client, functions, sensor, exceptions)
- `src/python_operator_task/`: runtime compatibility shim for Python Operator tasks
- `databricks.yml`: bundle resources and job definitions
- `tasks/`: notebook-based workflow tasks
- `notebooks/`: setup and validation notebooks
- `docs/`: supplemental migration/methodology artifacts

## Functions

Primary function entry points exposed by `hightouch_databricks_plugin`:

- `trigger_hightouch_sync`
- `get_hightouch_sync_status`
- `get_hightouch_sync_result`

These are callable as Databricks task entrypoints and support task value propagation for downstream steps.

## Sensor

`HightouchSyncSensor` monitors a specific Hightouch sync request and defers between polls until a terminal state:

- `success` / `warning` -> task completes
- `failed` / `cancelled` -> task fails with actionable error
- `queued` / `running` / `interrupted` -> task defers and retries later

The sensor is implemented against the `python_operator_task` contract to run in Databricks Python Operator workflows.

## Hackathon workflow

The bundle defines a dedicated hackathon job:

- `hightouch_sync_completion_sensor`

Flow:

1. Trigger sync using `trigger_hightouch_sync`
2. Wait for completion using `HightouchSyncSensor`

This gives an end-to-end “external job completion sensor” demonstration aligned to the hackathon pattern.

## Deploy and run

From this repo root:

```bash
python3 setup.py bdist_wheel
databricks bundle validate -p DEFAULT
databricks bundle deploy -p DEFAULT
databricks bundle run hightouch_sync_completion_sensor -p DEFAULT
```

## Runtime customization

`hightouch_sync_completion_sensor` supports job parameters:

- `conn_id` (default: `hightouch`)
- `sync_id` (default: `2771312`)
- `full_resync` (`true` / `false`)

Override per run to test different syncs without code changes.

## Security and governance

Hightouch API authentication is loaded from:

1. explicit function parameter (test scenarios)
2. Databricks runtime secret scope (`hightouch.api_key`)
3. environment variable fallback for local development

No raw API keys are required in task code.

## Notes

- This repo includes both notebook-task examples and Python Operator-style sensor/function flow.
- The hackathon sensor validation run was executed successfully in e2 demo field engineering workspace.
