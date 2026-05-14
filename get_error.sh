#!/bin/bash
RUN_ID=$(databricks jobs list-runs --job-id 51327366278345 --profile DEFAULT --output json --limit 1 | jq -r '.[0].run_id')
echo "Latest Run ID: $RUN_ID"

TASK_RUN=$(databricks jobs get-run $RUN_ID --profile DEFAULT --output json | jq -r '.tasks[] | select(.task_key == "trigger_sync") | .run_id' | head -1)
echo "Task Run ID: $TASK_RUN"
echo ""
echo "Error output:"
databricks jobs get-run-output $TASK_RUN --profile DEFAULT --output json 2>&1 | jq -r '.error // .notebook_output.result // "No output"'
