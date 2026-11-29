"""Cloud browser-test backend; accepts a verified bundle or fixed numerical fixture."""

import os
import tempfile
from pathlib import Path

import uvicorn
from conftest import write_fixed_bundle

from latmove_tgn.api.live_app import create_app
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine

if __name__ == "__main__":
    work = Path(__file__).resolve().parents[2] / ".build"
    with tempfile.TemporaryDirectory(prefix="phase2-browser-", dir=work) as temporary:
        root = Path(temporary)
        configured = os.environ.get("PHASE2_BROWSER_BUNDLE")
        bundle = InferenceBundle(Path(configured) if configured
                                 else write_fixed_bundle(root / "bundle"))
        engine = StreamEngine(root / "stream.sqlite", bundle, "browser-fixture",
                              lateness_seconds=.1, mode="demonstration")
        app = create_app(engine=engine, write_token="test-writer", read_token="test-reader")
        uvicorn.run(app, host="127.0.0.1", port=18114, log_level="warning")
