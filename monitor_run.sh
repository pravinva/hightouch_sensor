#!/bin/bash
RUN_ID=642683615505254

echo "🚀 Monitoring Test Run: $RUN_ID"
echo ""
echo "Run URL: https://e2-demo-field-eng.cloud.databricks.com/?o=1444828305810485#job/51327366278345/run/$RUN_ID"
echo ""

for i in {1..30}; do
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "Check $i - $(date +%H:%M:%S)"

    databricks jobs get-run $RUN_ID --profile DEFAULT --output json 2>/dev/null | \
        jq -r '.tasks[] | "  \(.task_key): \(.state.life_cycle_state)"' 2>/dev/null

    task2_status=$(databricks jobs get-run $RUN_ID --profile DEFAULT --output json 2>/dev/null | \
        jq -r '.tasks[] | select(.task_key == "trigger_sync") | .state.life_cycle_state' 2>/dev/null)

    if [ "$task2_status" = "TERMINATED" ]; then
        echo ""
        echo "✅ Task 2 completed! Checking for auto-discovery in logs..."
        break
    fi

    sleep 15
done
