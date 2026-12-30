#!/bin/bash
# Cloud-only canonical audit/uncertainty; no new training. One bounded worker.
set -euo pipefail
exec > /var/log/phase2-bootstrap.log 2>&1
export DEBIAN_FRONTEND=noninteractive
export AWS_DEFAULT_REGION=us-east-1
S3=s3://mlcha-2026-908768512420/latmove/phase2-20261113/session-03
PREVIOUS=s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-02
RUNSET=bf5df0f669b8b827fa8c5b0c4b78c6d8c21520c30fbcf968fce1565d593b0c1a
mkdir -p /opt/phase2/evidence /opt/phase2/runtime
date +%s > /opt/phase2/start-time
systemd-run --unit=phase2-hard-limit --on-active=100m /sbin/shutdown -h now
finish() {
  rc=$?
  trap - EXIT
  set +e
  printf '{"returncode":%s,"finished_unix":%s}\n' "$rc" "$(date +%s)" > /opt/phase2/evidence/session-status.json
  if command -v aws >/dev/null; then
    aws s3 sync /opt/phase2/evidence/ "$S3/evidence/" --only-show-errors
    aws s3 cp /var/log/phase2-bootstrap.log "$S3/bootstrap.log" --only-show-errors
    aws s3 sync /opt/phase2/evidence/ "$S3/attempt-03/evidence/" --only-show-errors
    aws s3 cp /var/log/phase2-bootstrap.log "$S3/attempt-03/bootstrap.log" --only-show-errors
  fi
  /sbin/shutdown -h now
  exit "$rc"
}
trap finish EXIT
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl
python3 -m venv /opt/phase2/venv
source /opt/phase2/venv/bin/activate
pip install -q --upgrade pip
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout boto3 awscli torch-geometric fastapi httpx typer xgboost uvicorn ruff
export STAR_TGN_CLOUD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=/opt/phase2/source/src:/opt/phase2/source
export PHASE2_EVIDENCE=/opt/phase2/evidence
aws s3 cp "$S3/v3/source.zip" /opt/phase2/source.zip --only-show-errors
aws s3 cp "$S3/v3/source.json" /opt/phase2/source.json --only-show-errors
python -c "import json,hashlib; from pathlib import Path; p=Path('/opt/phase2'); assert hashlib.sha256((p/'source.zip').read_bytes()).hexdigest()==json.loads((p/'source.json').read_text())['sha256']"
mkdir -p /opt/phase2/source /opt/phase2/runtime/training-source
unzip -q /opt/phase2/source.zip -d /opt/phase2/source
# Independently compare archived training source with its original recorded hash.
aws s3 cp "$PREVIOUS/source.zip" /opt/phase2/runtime/training-source.zip --only-show-errors
echo '512753491809013fc93ce5f7b68f93fde9aa36d47cc704a0b084712bd3a0a3bb  /opt/phase2/runtime/training-source.zip' | sha256sum -c -
unzip -q /opt/phase2/runtime/training-source.zip -d /opt/phase2/runtime/training-source
cd /opt/phase2/source
python -c "import json,platform,torch; from pathlib import Path; Path('/opt/phase2/evidence/environment.json').write_text(json.dumps({'platform':platform.platform(),'torch':torch.__version__},indent=2))"
python -m pip freeze > /opt/phase2/evidence/dependencies.txt
timeout 10m python -m pytest tests/phase2 -q --junitxml /opt/phase2/evidence/pytest.xml > /opt/phase2/evidence/verification.log 2>&1
python -m ruff check cloud/phase2/uncertainty.py cloud/phase2/regenerate_canonical.py tests/phase2/test_canonical_analysis.py > /opt/phase2/evidence/ruff.log 2>&1
aws s3 sync "$PREVIOUS/evidence/canonical/$RUNSET/" "/opt/phase2/runtime/$RUNSET/" --only-show-errors
aws s3 sync /opt/phase2/evidence/ "$S3/evidence/" --only-show-errors
timeout 70m python -m cloud.phase2.regenerate_canonical "/opt/phase2/runtime/$RUNSET" --training-source /opt/phase2/runtime/training-source --output /opt/phase2/evidence/analysis > /opt/phase2/evidence/analysis.log 2>&1
aws s3 sync /opt/phase2/evidence/ "$S3/attempt-03/evidence/" --only-show-errors
# Compile the staged paper on the cloud, using portable TeX Gyre font fallbacks.
apt-get install -y -qq --no-install-recommends texlive-xetex texlive-publishers texlive-fonts-recommended fonts-texgyre
mkdir -p /opt/phase2/evidence/paper
cp paper/phase2/main.tex paper/phase2/references.bib /opt/phase2/evidence/paper/
cp /opt/phase2/evidence/analysis/canonical-results.tex /opt/phase2/evidence/paper/
cd /opt/phase2/evidence/paper
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile1.log 2>&1
bibtex main > bib.log 2>&1
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile2.log 2>&1
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile3.log 2>&1
