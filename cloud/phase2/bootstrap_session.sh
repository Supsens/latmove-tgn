#!/bin/bash
set -euo pipefail
exec > /var/log/phase2-bootstrap.log 2>&1
export DEBIAN_FRONTEND=noninteractive
mkdir -p /opt/phase2/evidence /opt/phase2/runtime
date +%s > /opt/phase2/start-time
# Instance shutdown behavior is terminate. This timer is independent of all jobs.
systemd-run --unit=phase2-hard-limit --on-active=110m /sbin/shutdown -h now
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl docker.io
curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
apt-get install -y -qq nodejs
python3 -m venv /opt/phase2/venv
source /opt/phase2/venv/bin/activate
pip install -q --upgrade pip
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout boto3 awscli torch-geometric fastapi httpx typer xgboost uvicorn ruff
systemctl enable --now docker
# All experiment/serving execution takes place here, never on the laptop.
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
python -c "import json,platform,torch; print(json.dumps({'state':'ready','platform':platform.platform(),'torch':torch.__version__}))" > /opt/phase2/evidence/bootstrap.json
aws s3 cp /opt/phase2/evidence/bootstrap.json s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-01/bootstrap.json --only-show-errors
cat > /opt/phase2/sync.sh <<'EOF'
#!/bin/bash
source /opt/phase2/venv/bin/activate
while true; do
  aws s3 sync /opt/phase2/evidence/ s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-01/evidence/ --only-show-errors
  aws s3 cp /var/log/phase2-bootstrap.log s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-01/bootstrap.log --only-show-errors
  sleep 30
done
EOF
chmod +x /opt/phase2/sync.sh
systemd-run --unit=phase2-artifact-sync /opt/phase2/sync.sh
echo 'Cloud runtime ready; awaiting bounded source/verification command.'
