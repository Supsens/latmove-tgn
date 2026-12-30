#!/bin/bash
# Run the four canonical TGN ablations as independent single-thread processes.
# Each model owns a disjoint, content-addressed cache/output subtree, so parallel
# execution cannot collide. The runset identity is the full four-model set and is
# written identically by every process. A deadline interrupt (exit 75) checkpoints
# cleanly and is resumable; any other non-zero exit is a failure.
set -uo pipefail
source /opt/phase2/venv/bin/activate
source /opt/phase2/runtime/environment

DATASET="${PHASE2_CANONICAL_DATASET:-/opt/phase2/runtime/lanl-auth}"
OUTPUT="${PHASE2_CANONICAL_OUTPUT:-/opt/phase2/evidence/canonical}"
CACHE="${PHASE2_CANONICAL_CACHE:-/opt/phase2/runtime/cache}"
EVIDENCE="${PHASE2_EVIDENCE:-/opt/phase2/evidence}"
export STAR_TGN_DEADLINE="${STAR_TGN_DEADLINE:?STAR_TGN_DEADLINE must be set}"
mkdir -p "$OUTPUT" "$CACHE" "$EVIDENCE"

if [ ! -f "$DATASET/manifest.json" ]; then
  aws s3 sync s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/003-prepare-auth/lanl-auth/ \
    "$DATASET/" --only-show-errors
fi

MODELS=(tgn tgn_no_memory tgn_no_time tgn_no_edge_features)
declare -A PIDS
for name in "${MODELS[@]}"; do
  python -m cloud.phase2.run_matrix "$DATASET" --output "$OUTPUT" --cache "$CACHE" \
    --models "$name" > "$EVIDENCE/canonical-$name.log" 2>&1 &
  PIDS[$name]=$!
  echo "launched $name pid=${PIDS[$name]}"
done

overall=0
declare -A CODES
for name in "${MODELS[@]}"; do
  wait "${PIDS[$name]}"
  code=$?
  CODES[$name]=$code
  echo "finished $name exit=$code"
  if [ "$code" -ne 0 ] && [ "$code" -ne 75 ]; then overall=1; fi
  if [ "$code" -eq 75 ] && [ "$overall" -eq 0 ]; then overall=75; fi
done

python - "$EVIDENCE/canonical-status.json" "$overall" "${CODES[tgn]}" "${CODES[tgn_no_memory]}" "${CODES[tgn_no_time]}" "${CODES[tgn_no_edge_features]}" <<'PY'
import json, sys, time
path, overall, *codes = sys.argv[1:]
codes = {n: int(c) for n, c in zip(("tgn","tgn_no_memory","tgn_no_time","tgn_no_edge_features"), codes)}
state = "complete" if overall == "0" else "interrupted" if overall == "75" else "failed"
json.dump({"state": state, "finished_at": time.time(), "exit_codes": codes,
           "deadline": __import__("os").environ.get("STAR_TGN_DEADLINE")},
          open(path, "w"), indent=2)
print(json.dumps({"state": state, "exit_codes": codes}))
PY
exit "$overall"