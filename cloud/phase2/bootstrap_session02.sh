#!/bin/bash
# Bounded session-02: canonical TGN ablation matrix on LANL auth, four parallel
# single-thread model processes. Training only (no lab/browser). Independent hard
# termination; durable S3 evidence sync; terminate as soon as work finishes.
set -euo pipefail
exec > /var/log/phase2-bootstrap.log 2>&1
export DEBIAN_FRONTEND=noninteractive
S3=s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-02
mkdir -p /opt/phase2/evidence /opt/phase2/runtime
date +%s > /opt/phase2/start-time
# Independent backstop: terminate at 360 minutes regardless of job state.
systemd-run --unit=phase2-hard-limit --on-active=360m /sbin/shutdown -h now
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl
python3 -m venv /opt/phase2/venv
source /opt/phase2/venv/bin/activate
pip install -q --upgrade pip
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout boto3 awscli torch-geometric fastapi httpx typer xgboost uvicorn ruff
cat > /opt/phase2/runtime/environment <<'EOF'
export STAR_TGN_CLOUD=1
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=/opt/phase2/source/src:/opt/phase2/source
export PHASE2_EVIDENCE=/opt/phase2/evidence
export AWS_DEFAULT_REGION=us-east-1
EOF
source /opt/phase2/runtime/environment
cat > /opt/phase2/sync.sh <<EOF
#!/bin/bash
source /opt/phase2/venv/bin/activate
while true; do
  aws s3 sync /opt/phase2/evidence/ $S3/evidence/ --only-show-errors
  aws s3 cp /var/log/phase2-bootstrap.log $S3/bootstrap.log --only-show-errors
  sleep 30
done
EOF
chmod +x /opt/phase2/sync.sh
systemd-run --unit=phase2-artifact-sync /opt/phase2/sync.sh
python -c "import json,platform,torch; print(json.dumps({'state':'ready','platform':platform.platform(),'torch':torch.__version__}))" > /opt/phase2/evidence/bootstrap.json
aws s3 cp /opt/phase2/evidence/bootstrap.json $S3/bootstrap.json --only-show-errors
# Fetch and verify the immutable source bundle.
aws s3 cp $S3/source.zip /opt/phase2/source.zip --only-show-errors
echo '512753491809013fc93ce5f7b68f93fde9aa36d47cc704a0b084712bd3a0a3bb  /opt/phase2/source.zip' | sha256sum -c -
mkdir -p /opt/phase2/source
unzip -q /opt/phase2/source.zip -d /opt/phase2/source
ln -s /opt/phase2/venv /opt/phase2/source/.venv
cd /opt/phase2/source
# Provenance gate: verification must pass before any training.
if python -m pytest tests/phase2 -q --junitxml /opt/phase2/evidence/pytest.xml > /opt/phase2/evidence/verification.log 2>&1; then
  echo passed > /opt/phase2/evidence/verification-state.txt
else
  echo failed > /opt/phase2/evidence/verification-state.txt
  aws s3 sync /opt/phase2/evidence/ $S3/evidence/ --only-show-errors
  shutdown -h now
fi
# Train with a deadline 40 minutes before the hard backstop, leaving upload time.
export STAR_TGN_DEADLINE=$(( $(cat /opt/phase2/start-time) + 19200 ))
bash cloud/phase2/run_canonical_parallel.sh > /opt/phase2/evidence/canonical-driver.log 2>&1 || true
aws s3 sync /opt/phase2/evidence/ $S3/evidence/ --only-show-errors
shutdown -h now