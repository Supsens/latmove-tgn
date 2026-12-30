#!/bin/bash
set -euo pipefail
exec > /var/log/star-bootstrap.log 2>&1
export DEBIAN_FRONTEND=noninteractive
mkdir -p /opt/star-v3
date +%s > /opt/star-v3/start-time
# Instance-initiated shutdown is configured to TERMINATE, including its EBS disk.
systemd-run --unit=star-hard-limit --on-active=6h /sbin/shutdown -h now
apt-get update -qq
apt-get install -y -qq python3-venv unzip curl
python3 -m venv /opt/star-venv
source /opt/star-venv/bin/activate
pip install -q --upgrade pip
pip install -q torch --index-url https://download.pytorch.org/whl/cpu
pip install -q numpy scipy scikit-learn polars pyarrow duckdb pydantic pyyaml psutil pytest pytest-timeout boto3 awscli torch-geometric fastapi httpx typer xgboost
export STAR_TGN_CLOUD=1
export STAR_BUCKET=mlcha-2026-908768512420
export STAR_PREFIX=latmove/star-v3-20261106
export STAR_TGN_DEADLINE=$(( $(cat /opt/star-v3/start-time) + 21000 ))
aws s3 cp s3://$STAR_BUCKET/$STAR_PREFIX/queue_worker.py /opt/star-v3/queue_worker.py --only-show-errors
python /opt/star-v3/queue_worker.py
