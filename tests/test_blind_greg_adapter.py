from scripts import blind_greg_adapter as audit


def test_permissive_auth_screen_cannot_turn_permitted_network_traffic_into_a_login():
    row = dict(log_type="windows_security_event", event_type="network_connection", event_id="5156",
               protocol="RDP", source_ip="10.0.2.1", destination_ip="10.0.2.2", success="true")
    assert not audit.auth_candidate(row)
    real = dict(row, event_type="login_success", event_id="4624")
    assert audit.auth_candidate(real)
    assert not audit.auth_candidate(dict(real, success="false"))
    assert not audit.auth_candidate(dict(real, log_type="siem_alert"))


def test_directed_endpoints_must_both_exist_and_be_distinct():
    assert audit.ip_pair(dict(source_ip="10.0.0.22")) is None
    assert audit.ip_pair(dict(source_ip="10.0.0.22", destination_ip="10.0.0.22")) is None
    assert audit.ip_pair(dict(source_ip="10.0.0.22", destination_ip="10.0.0.2")) == ("10.0.0.22", "10.0.0.2")


def test_fork_is_not_contiguous_but_forward_successor_is():
    def event(t, a, b):
        return {"timestamp": t, "source_ip": f"10.0.0.{a}", "destination_ip": f"10.0.0.{b}"}

    fork = [event("01", 2, 7), event("02", 2, 4), event("01", 7, 9)]
    assert audit.link_count(fork) == 0
    assert audit.link_count([*fork, event("03", 4, 8)]) == 1
