#!/bin/bash
set -euo pipefail
source /opt/phase2/venv/bin/activate
source /opt/phase2/runtime/environment
export PYTHONPATH="$PWD/src:$PWD"
export PHASE2_BROWSER_BUNDLE=/opt/phase2/evidence/trained-bundle
export PHASE2_LAB_JOURNAL=/opt/phase2/evidence/lab-session01/stream.sqlite
export PHASE2_LAB_SCREENSHOT=/opt/phase2/evidence/real-lab-console.png
mkdir -p .build
test -e .venv || ln -s /opt/phase2/venv .venv
cd dashboard
npm ci --no-audit --no-fund
npm run typecheck
npm test -- --run lib/__tests__/live.test.ts
npm run build
npx playwright install --with-deps chrome
npx playwright test --config playwright.cloud.config.ts
