#!/bin/bash
# Original-account verification only; new-account research continuation is blocked.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive AWS_DEFAULT_REGION=us-east-1
S3=s3://mlcha-2026-908768512420/latmove/phase2-20261115/flow-verification
ROOT=/opt/flow-check
mkdir -p "$ROOT/evidence/results" "$ROOT/runtime"
exec > >(tee "$ROOT/bootstrap.log" /dev/console) 2>&1
START=$(date +%s)
systemd-run --unit=flow-verify-hard-limit --on-active=60m /sbin/shutdown -h now
finish() {
  rc=$?
  trap - EXIT
  set +e
  printf '{"returncode":%s,"started_unix":%s,"finished_unix":%s}\n' "$rc" "$START" "$(date +%s)" > "$ROOT/evidence/session-status.json"
  if command -v aws >/dev/null; then
    aws s3 sync "$ROOT/evidence/" "$S3/evidence/" --only-show-errors
    aws s3 cp "$ROOT/bootstrap.log" "$S3/bootstrap.log" --only-show-errors
  fi
  /sbin/shutdown -h now
  exit "$rc"
}
trap finish EXIT
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl
python3 -m venv "$ROOT/venv"
source "$ROOT/venv/bin/activate"
pip install -q awscli boto3
aws s3 cp "$S3/controller-v3.zip" "$ROOT/runtime/controller.zip" --only-show-errors
aws s3 cp "$S3/controller-v3.json" "$ROOT/runtime/controller.json" --only-show-errors
python -c "import hashlib,json; from pathlib import Path; p=Path('$ROOT/runtime'); assert hashlib.sha256((p/'controller.zip').read_bytes()).hexdigest()==json.loads((p/'controller.json').read_text())['sha256']"
mkdir -p "$ROOT/controller" "$ROOT/training"
unzip -q "$ROOT/runtime/controller.zip" -d "$ROOT/controller"
pip install -q 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout torch-geometric fastapi httpx typer xgboost uvicorn ruff
export STAR_TGN_CLOUD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$ROOT/controller/src:$ROOT/controller
export STAR_TGN_DEADLINE=$(( START + 3000 ))
python -m pip freeze > "$ROOT/evidence/dependencies.txt"
cd "$ROOT/controller"
python -m ruff check cloud/phase2/flow_continue.py cloud/phase2/flow_sync.py tests/phase2/test_flow_resume.py > "$ROOT/evidence/ruff.log" 2>&1
timeout 10m python -m pytest tests/phase2 -q --junitxml "$ROOT/evidence/pytest.xml" > "$ROOT/evidence/verification.log" 2>&1
bash -n cloud/phase2/bootstrap_flow_continue.sh
bash -n cloud/phase2/bootstrap_flow_verify.sh
# Exercise commit-last S3 publish/restore using this instance role and real S3.
mkdir -p "$ROOT/sync-check/evidence"
printf 'frozen test payload\n' > "$ROOT/sync-check/evidence/payload.txt"
python cloud/phase2/flow_sync.py publish --bucket mlcha-2026-908768512420 --prefix latmove/phase2-20261115/flow-verification/sync-check --root "$ROOT/sync-check" > "$ROOT/evidence/s3-publish.json"
python cloud/phase2/flow_sync.py restore --bucket mlcha-2026-908768512420 --prefix latmove/phase2-20261115/flow-verification/sync-check --root "$ROOT/sync-restored"
cmp "$ROOT/sync-check/evidence/payload.txt" "$ROOT/sync-restored/evidence/payload.txt"
printf 'passed\n' > "$ROOT/evidence/s3-roundtrip.txt"
# Audit the imported real cache; no continuation training is invoked here.
aws s3 cp "$S3/inputs/source.zip" "$ROOT/runtime/training.zip" --only-show-errors
echo "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489  $ROOT/runtime/training.zip" | sha256sum -c -
unzip -q "$ROOT/runtime/training.zip" -d "$ROOT/training"
aws s3 sync "$S3/inputs/cache/" "$ROOT/cache/" --only-show-errors
aws s3 sync "$S3/inputs/results/" "$ROOT/evidence/results/" --only-show-errors
aws s3 sync s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/005-prepare-flow/lanl-flow/ "$ROOT/dataset/" --only-show-errors
unset PYTHONPATH
cd "$ROOT/training"
timeout 25m python "$ROOT/controller/cloud/phase2/flow_continue.py" --source "$ROOT/training" --dataset "$ROOT/dataset" --cache "$ROOT/cache" --evidence "$ROOT/evidence" --seeds 42 --audit-only > "$ROOT/evidence/cache-audit.log" 2>&1
