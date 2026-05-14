#!/bin/bash

echo "🚀 Starting Hightouch Workflow Test with Serverless Compute"
echo "=========================================================="
echo ""

# Run the job
RUN_OUTPUT=$(databricks jobs run-now 51327366278345 --profile DEFAULT --output json 2>&1)
RUN_ID=$(echo "$RUN_OUTPUT" | jq -r '.run_id' 2>/dev/null)

if [ -z "$RUN_ID" ] || [ "$RUN_ID" = "null" ]; then
    echo "❌ Failed to start job"
    echo "$RUN_OUTPUT"
    exit 1
fi

echo "✅ Job started successfully"
echo "Run ID: $RUN_ID"
echo "Run URL: https://e2-demo-field-eng.cloud.databricks.com/?o=1444828305810485#job/51327366278345/run/$RUN_ID"
echo ""
echo "Monitoring progress..."
echo ""

# Monitor the run
for i in {1..60}; do
    sleep 15

    RUN_STATUS=$(databricks jobs get-run $RUN_ID --profile DEFAULT --output json 2>/dev/null)
    STATE=$(echo "$RUN_STATUS" | jq -r '.state.life_cycle_state' 2>/dev/null)
    RESULT=$(echo "$RUN_STATUS" | jq -r '.state.result_state' 2>/dev/null)

    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "[Check $i] Run State: $STATE | Result: $RESULT"

    # Show task status
    echo "$RUN_STATUS" | jq -r '.tasks[]? | "  \(.task_key): \(.state.life_cycle_state // "PENDING")"' 2>/dev/null

    if [ "$STATE" = "TERMINATED" ]; then
        echo ""
        if [ "$RESULT" = "SUCCESS" ]; then
            echo "✅ ✅ ✅ JOB COMPLETED SUCCESSFULLY! ✅ ✅ ✅"
            echo ""
            echo "Getting task outputs..."

            # Get task 2 output for auto-discovery logs
            TASK2_RUN_ID=$(echo "$RUN_STATUS" | jq -r '.tasks[]? | select(.task_key == "trigger_sync") | .run_id' 2>/dev/null)
            if [ -n "$TASK2_RUN_ID" ]; then
                echo ""
                echo "Task 2 (trigger_sync) logs:"
                databricks jobs get-run-output $TASK2_RUN_ID --profile DEFAULT 2>/dev/null | jq -r '.notebook_output.result' 2>/dev/null || echo "(logs not available)"
            fi

            exit 0
        else
            echo "❌ JOB FAILED: $RESULT"
            echo ""
            echo "Task errors:"
            echo "$RUN_STATUS" | jq -r '.tasks[]? | select(.state.result_state == "FAILED") | "  \(.task_key): \(.state.state_message // "unknown error")"' 2>/dev/null
            exit 1
        fi
    fi
done

echo ""
echo "⏰ Monitoring timeout after 15 minutes"
echo "Job may still be running - check URL above"
exit 1
