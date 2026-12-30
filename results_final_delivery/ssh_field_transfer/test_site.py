import pytest

from results_final_delivery.ssh_field_transfer import site


def test_only_auth_logs_and_label_files():
    assert site.member_kind("site/host/app/auth.log.2.gz") == "auth"
    assert site.member_kind("site/label-rules.yaml") == "rules"
    assert site.member_kind("site/auth.log.zip") is None
    assert site.member_kind("site/access.log") is None
    assert site.member_kind("site/syslog.1") is None


def test_parse_only_definite_server_outcomes():
    line = ("2025-09-22T12:00:01+07:00 host sshd[22]: Accepted publickey "
            "for alias from 192.0.2.5 port 50000 ssh2")
    parsed = site.parse(line)
    assert parsed[1:] == ("192.0.2.5", "host", True)
    assert site.parse(line.replace("Accepted publickey", "Failed password"))[-1] is False
    assert site.parse(line.replace("Accepted publickey", "Connection closed")) is None
    assert site.parse(line.replace("192.0.2.5", "no-source")) is None
    assert site.parse(line.replace("sshd[22]", "dovecot[22]")) is None


def test_remote_reader_rejects_seek_outside():
    with pytest.raises(ValueError):
        site.RemoteZip("x", None).seek(-1)
