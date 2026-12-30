import pytest

from latmove_tgn.connectors.forwarder import ArchiveForwarder
from latmove_tgn.connectors.wazuh import normalize


def test_host_aliases_connect_real_source_ips_to_agent_hosts(tmp_path):
    record = {"timestamp": "2026-11-11T04:00:00Z", "id": "123",
              "decoder": {"name": "sshd"}, "agent": {"name": "host-b"},
              "data": {"srcip": "172.30.42.11", "dstuser": "lab"},
              "full_log": "Accepted publickey for lab from 172.30.42.11"}
    event = normalize(record, environment="lab", producer="manager", fallback_id="unused",
                      host_aliases={"172.30.42.11": "host-a"})
    assert (event.source_host, event.destination_host) == ("host-a", "host-b")
    archive = tmp_path / "archive.json"
    archive.write_text("")
    cursor = tmp_path / "cursor.sqlite"
    forwarder = ArchiveForwarder(archive, cursor, "http://test", "writer", "lab", "manager",
                                 host_aliases={"172.30.42.11": "host-a"})
    forwarder.step()
    forwarder.close()
    with pytest.raises(ValueError, match="configuration mismatch"):
        ArchiveForwarder(archive, cursor, "http://test", "writer", "lab", "manager",
                         host_aliases={"172.30.42.11": "different-host"})
