#!/bin/bash
# Lightweight paper-only completion of session 03; no model/data execution.
set -euo pipefail
exec > >(tee /var/log/phase2-paper-bootstrap.log /dev/console) 2>&1
export DEBIAN_FRONTEND=noninteractive AWS_DEFAULT_REGION=us-east-1
S3=s3://mlcha-2026-908768512420/latmove/phase2-20261113/session-03
mkdir -p /opt/phase2/evidence/paper /opt/phase2/runtime
systemd-run --unit=phase2-hard-limit --on-active=60m /sbin/shutdown -h now
finish() {
  rc=$?
  trap - EXIT
  set +e
  printf '{"returncode":%s,"finished_unix":%s}\n' "$rc" "$(date +%s)" > /opt/phase2/evidence/paper-status.json
  if command -v aws >/dev/null; then
    aws s3 sync /opt/phase2/evidence/ "$S3/attempt-05/evidence/" --only-show-errors
    aws s3 cp /var/log/phase2-paper-bootstrap.log "$S3/attempt-05/bootstrap.log" --only-show-errors
    if [ "$rc" -eq 0 ]; then
      aws s3 sync /opt/phase2/evidence/paper/ "$S3/evidence/paper/" --only-show-errors
      aws s3 cp /opt/phase2/evidence/paper-status.json "$S3/evidence/paper-status.json" --only-show-errors
    fi
  fi
  /sbin/shutdown -h now
  exit "$rc"
}
trap finish EXIT
apt-get update -qq
apt-get install -y -qq --no-install-recommends python3-venv unzip curl
python3 -m venv /opt/phase2/venv
source /opt/phase2/venv/bin/activate
pip install -q awscli
# Install the cloud control-plane client before the document dependencies, so
# later package/build failures always have a durable S3 status and log.
aws s3 cp /var/log/phase2-paper-bootstrap.log "$S3/attempt-05/bootstrap.log" --only-show-errors
apt-get install -y -qq --no-install-recommends texlive-xetex texlive-publishers texlive-fonts-recommended fonts-texgyre poppler-utils
aws s3 cp "$S3/v5/source.zip" /opt/phase2/runtime/source.zip --only-show-errors
aws s3 cp "$S3/v5/source.json" /opt/phase2/runtime/source.json --only-show-errors
python3 -c "import json,hashlib; from pathlib import Path; p=Path('/opt/phase2/runtime'); assert hashlib.sha256((p/'source.zip').read_bytes()).hexdigest()==json.loads((p/'source.json').read_text())['sha256']"
unzip -q /opt/phase2/runtime/source.zip 'paper/phase2/main.tex' 'paper/phase2/references.bib' -d /opt/phase2/runtime/source
cp /opt/phase2/runtime/source/paper/phase2/main.tex /opt/phase2/runtime/source/paper/phase2/references.bib /opt/phase2/evidence/paper/
aws s3 sync "$S3/attempt-03/evidence/analysis/" /opt/phase2/runtime/analysis/ --only-show-errors
python3 -c "import json,hashlib; from pathlib import Path; p=Path('/opt/phase2/runtime/analysis'); m=json.loads((p/'analysis_manifest.json').read_text()); assert m['run_count']==20 and m['paired_comparisons']==3; assert all(hashlib.sha256((p/k).read_bytes()).hexdigest()==v for k,v in m['artifact_hashes'].items())"
cp /opt/phase2/runtime/analysis/canonical-results.tex /opt/phase2/evidence/paper/
cd /opt/phase2/evidence/paper
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile1.log 2>&1
bibtex main > bib.log 2>&1
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile2.log 2>&1
xelatex -interaction=nonstopmode -halt-on-error main.tex > compile3.log 2>&1
pdfinfo main.pdf > pdfinfo.txt
pdftotext -layout main.pdf extracted.txt
python3 -c "from pathlib import Path; p=' '.join(Path('extracted.txt').read_text().split()); assert all(v in p for v in ('0.018521','0.017118','intervals include zero'))"
pdftoppm -scale-to 1600 -png main.pdf page
python3 -c "import hashlib,json; from pathlib import Path; p=Path('.'); a=Path('/opt/phase2/runtime/analysis/analysis_manifest.json'); receipt={'status':'passed','analysis_manifest_sha256':hashlib.sha256(a.read_bytes()).hexdigest(),'source_archive_sha256':json.loads(Path('/opt/phase2/runtime/source.json').read_text())['sha256'],'artifact_hashes':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir() if f.is_file()},'checks':['three XeLaTeX passes and BibTeX','audited analysis hashes','PDF text contains primary AP and paired difference','multiplicity conclusion present'],'scope':'staged manuscript engineering verification; independent held-out efficacy pending'}; Path('paper-receipt.json').write_text(json.dumps(receipt,indent=2))"
