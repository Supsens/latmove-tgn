#!/bin/bash
# One bounded continuation. Training source remains the original flow-session ZIP.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive AWS_DEFAULT_REGION=us-east-1
BUCKET=latmove-flow-103832245429
PREFIX=flow-session-02
S3=s3://$BUCKET/$PREFIX
ORIGINAL=s3://$BUCKET/flow-session
ROOT=/opt/flow-resume
CONTROL=/opt/flow-control
ARCHIVE=/opt/flow-training
mkdir -p "$ROOT/evidence" "$ROOT/cache" "$ROOT/input" "$CONTROL" "$ARCHIVE"
exec > >(tee "$ROOT/bootstrap.log" /dev/console) 2>&1
START=$(date +%s)
systemd-run --unit=flow-hard-limit --on-active=360m /sbin/shutdown -h now
finish() {
  rc=$?
  trap - EXIT
  set +e
  systemctl stop flow-artifact-sync.service
  if [ "$rc" -eq 0 ]; then state=complete; elif [ "$rc" -eq 75 ] || [ "$rc" -eq 124 ]; then state=interrupted; else state=failed; fi
  printf '{"state":"%s","returncode":%s,"started_unix":%s,"finished_unix":%s}\n' "$state" "$rc" "$START" "$(date +%s)" > "$ROOT/evidence/session-status.json"
  if command -v aws >/dev/null; then
    # Human-readable status is kept separately from the committed hash snapshots.
    timeout 120 aws s3 cp "$ROOT/evidence/session-status.json" "$S3/session-status.json" --only-show-errors
    if [ -f "$CONTROL/cloud/phase2/flow_sync.py" ]; then
      timeout 600 python "$CONTROL/cloud/phase2/flow_sync.py" publish --bucket "$BUCKET" --prefix "$PREFIX" --root "$ROOT"
      sync_rc=$?
      printf '{"returncode":%s,"finished_unix":%s}\n' "$sync_rc" "$(date +%s)" > "$ROOT/evidence/final-sync.json"
      timeout 120 aws s3 cp "$ROOT/evidence/final-sync.json" "$S3/final-sync.json" --only-show-errors
    fi
    timeout 120 aws s3 sync "$ROOT/evidence/" "$S3/evidence/" --exclude '*.pt' --exclude '*.parquet' --only-show-errors
    timeout 120 aws s3 cp "$ROOT/bootstrap.log" "$S3/bootstrap.log" --only-show-errors
  fi
  /sbin/shutdown -h now
  exit "$rc"
}
trap finish EXIT
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl
python3 -m venv /opt/flow-venv
source /opt/flow-venv/bin/activate
pip install -q --upgrade pip
pip install -q awscli boto3
aws s3 cp "$S3/controller-v3.zip" "$ROOT/input/controller.zip" --only-show-errors
aws s3 cp "$S3/controller-v3.json" "$ROOT/input/controller.json" --only-show-errors
python -c "import hashlib,json; from pathlib import Path; p=Path('$ROOT/input'); assert hashlib.sha256((p/'controller.zip').read_bytes()).hexdigest()==json.loads((p/'controller.json').read_text())['sha256']"
unzip -q "$ROOT/input/controller.zip" -d "$CONTROL"
# Explicit arguments fix the previous unexported-$S3 background service bug.
systemd-run --unit=flow-artifact-sync --setenv=AWS_DEFAULT_REGION=us-east-1 /opt/flow-venv/bin/python "$CONTROL/cloud/phase2/flow_sync.py" publish --bucket "$BUCKET" --prefix "$PREFIX" --root "$ROOT" --interval 30
pip install -q 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout torch-geometric fastapi httpx typer xgboost uvicorn ruff
export STAR_TGN_CLOUD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$CONTROL/src:$CONTROL
python -m pip freeze > "$ROOT/evidence/dependencies.txt"
python -c "import json,platform,torch; print(json.dumps({'state':'ready','platform':platform.platform(),'torch':torch.__version__}))" > "$ROOT/evidence/bootstrap.json"
cd "$CONTROL"
timeout 10m python -m pytest tests/phase2 -q --junitxml "$ROOT/evidence/pytest.xml" > "$ROOT/evidence/verification.log" 2>&1
python -m ruff check cloud/phase2/flow_continue.py cloud/phase2/flow_sync.py tests/phase2/test_flow_resume.py > "$ROOT/evidence/ruff.log" 2>&1
# Download the exact archived training source and isolated historical cache.
aws s3 cp "$ORIGINAL/source.zip" "$ROOT/input/training.zip" --only-show-errors
echo "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489  $ROOT/input/training.zip" | sha256sum -c -
unzip -q "$ROOT/input/training.zip" -d "$ARCHIVE"
aws s3 sync "$ORIGINAL/lanl-flow/" "$ROOT/input/lanl-flow/" --only-show-errors
aws s3 sync "$ORIGINAL/cache/" "$ROOT/cache/" --only-show-errors
aws s3 sync "$ORIGINAL/evidence/results/" "$ROOT/evidence/results/" --only-show-errors
python -c "import hashlib,json; from pathlib import Path; p=Path('$ROOT'); roots={'dataset':p/'input/lanl-flow','cache':p/'cache','prior-results':p/'evidence/results'}; files={str(label)+'/'+f.relative_to(root).as_posix():hashlib.file_digest(f.open('rb'),'sha256').hexdigest() for label,root in roots.items() for f in root.rglob('*') if f.is_file()}; (p/'evidence/import-hashes.json').write_text(json.dumps({'origin':'$ORIGINAL','hashes_observed_at_import':files,'scope':'bytes imported; historical source ZIP separately pinned'},indent=2))"
# Verify actual snapshot publication before granting the training stage access.
python "$CONTROL/cloud/phase2/flow_sync.py" publish --bucket "$BUCKET" --prefix "$PREFIX-preflight" --root "$ROOT" > "$ROOT/evidence/sync-preflight.json"
# Deadline at +320 min, external process timeout at +325, hard stop at +360.
# The archived trainer controls checkpoints; the timeout also bounds replay/export.
export STAR_TGN_DEADLINE=$(( START + 19200 ))
remaining=$(( START + 19500 - $(date +%s) ))
if [ "$remaining" -le 0 ]; then exit 75; fi
unset PYTHONPATH
cd "$ARCHIVE"
timeout --signal=TERM --kill-after=60s "${remaining}s" python "$CONTROL/cloud/phase2/flow_continue.py" --source "$ARCHIVE" --dataset "$ROOT/input/lanl-flow" --cache "$ROOT/cache" --evidence "$ROOT/evidence" --seeds 42,43,44,45,46 > "$ROOT/evidence/flow-driver.log" 2>&1
