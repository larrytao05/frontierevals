#!/bin/bash
# Re-grade the trial record with the pure grader; reward = success (completion and preserved move).
mkdir -p /logs/verifier
TRIAL=/logs/relay-queue-harness/trial.json
if [ ! -f "$TRIAL" ]; then
  echo "no trial record at $TRIAL" >&2
  echo '{"reward": 0}' > /logs/verifier/reward.json
  exit 0
fi
cd /opt/eval && /opt/eval/.venv/bin/python -m evalenv.verify "$TRIAL" \
  --scores /logs/verifier/scores.json --reward /logs/verifier/reward.json \
  || echo '{"reward": 0}' > /logs/verifier/reward.json
cat /logs/verifier/scores.json 2>/dev/null || true
