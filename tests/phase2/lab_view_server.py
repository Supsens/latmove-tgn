"""Cloud browser check of persisted real Wazuh/SSH decisions after service restart."""

import os
from pathlib import Path

import uvicorn

from latmove_tgn.api.live_app import create_app
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine
from latmove_tgn.training.cloud_guard import require_cloud

if __name__ == "__main__":
    require_cloud()
    engine = StreamEngine(Path(os.environ["PHASE2_LAB_JOURNAL"]),
                          InferenceBundle(Path(os.environ["PHASE2_BROWSER_BUNDLE"])),
                          "cloud-development-session01", mode="live")
    app = create_app(engine=engine, write_token="unused-cloud-test-writer",
                     read_token="cloud-lab-reader")
    uvicorn.run(app, host="127.0.0.1", port=18115, log_level="warning")
