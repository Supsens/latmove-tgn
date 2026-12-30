import os
import subprocess
import sys
from pathlib import Path
from latmove_tgn.training.cloud_guard import require_cloud
require_cloud()
out=Path(os.environ['STAR_RESULTS']);out.mkdir(parents=True,exist_ok=True)
tests=['tests/unit/models/test_hybrid_state.py','tests/unit/models/test_star_tgn_hybrid.py',
       'tests/unit/models/test_reference_memory_commit.py',
       'tests/unit/features/test_completed_flows.py','tests/unit/data/test_protocol_v3.py',
       'tests/unit/evaluation/test_paired_v3.py','tests/integration/test_hybrid_cloud_training.py',
       'tests/integration/test_v3_cloud_pipeline.py']
sys.exit(subprocess.call([sys.executable,'-m','pytest',*tests,'-q',f'--junitxml={out}/verification.xml']))
