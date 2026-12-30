"""Send one Wazuh-format fixture through the real file tailer and HTTP boundary."""

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from latmove_tgn.connectors.forwarder import ArchiveForwarder
from latmove_tgn.connectors.wazuh import normalize

if __name__ == "__main__":
    record = {
        "timestamp": datetime.now(UTC).isoformat(), "id": "browser-auth-1",
        "agent": {"name": "fixture-target"}, "manager": {"name": "fixture-manager"},
        "decoder": {"name": "sshd"},
        "data": {"srcip": "192.0.2.10", "dstuser": "alice"},
        "full_log": "sshd: Accepted publickey for alice <script>window.injected = true</script>",
    }
    work = Path(__file__).resolve().parents[2] / ".build"
    with tempfile.TemporaryDirectory(prefix="phase2-forward-", dir=work) as temporary:
        root = Path(temporary)
        archive = root / "archives.json"
        archive.write_text(json.dumps(record) + "\n")
        forwarder = ArchiveForwarder(archive, root / "cursor.sqlite", "http://127.0.0.1:18114",
                                     "test-writer", "browser-fixture", "browser-test")
        try:
            assert forwarder.step()
        finally:
            forwarder.close()
    print(normalize(record, environment="browser-fixture", producer="browser-test",
                    fallback_id="unused").model_dump_json())
