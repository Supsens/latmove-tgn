"""Wazuh all-event JSON authentication mapping (SSH and Windows 4624/4625)."""

import json
from datetime import UTC, datetime

from latmove_tgn.api.live_schemas import LiveEvent

CONNECTOR_VERSION = "wazuh-auth-v1"


class UnsupportedRecord(ValueError):
    pass


def timestamp(value: str):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone; no local-time guessing")
    delta = parsed.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    micros = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    fraction = value.split(".", 1)[1] if "." in value else ""
    digits = ""
    for char in fraction:
        if not char.isdigit():
            break
        digits += char
    if len(digits) > 6 and any(char != "0" for char in digits[6:]):
        raise ValueError("sub-microsecond timestamp unsupported; preserve record for review")
    return micros, 10 ** (6 - min(len(digits), 6))


def normalize(record: dict, *, environment: str, producer: str, fallback_id: str,
              host_aliases: dict[str, str] | None = None) -> LiveEvent:
    data = record.get("data", {})
    raw = record.get("full_log") or json.dumps(record, ensure_ascii=False)
    win = data.get("win")
    if win:
        system, event = win.get("system", {}), win.get("eventdata", {})
        event_id = str(system.get("eventID", ""))
        if event_id not in {"4624", "4625"}:
            raise UnsupportedRecord("not a supported Windows authentication event")
        source, destination = event.get("ipAddress"), system.get("computer")
        user = event.get("targetUserName")
        auth, logon = event.get("authenticationPackageName"), event.get("logonType")
        outcome = "success" if event_id == "4624" else "failure"
        stamp = system.get("systemTime") or record.get("timestamp")
        provenance = "windows-systemTime" if system.get("systemTime") else "wazuh-manager-timestamp"
    else:
        if "sshd" not in record.get("decoder", {}).get("name", "").lower():
            raise UnsupportedRecord("not a supported SSH authentication record")
        if "Accepted " in raw:
            outcome = "success"
        elif "Failed " in raw or "Invalid user " in raw or "authentication failure" in raw:
            outcome = "failure"
        else:
            raise UnsupportedRecord("SSH record has no supported authentication outcome")
        source, destination = data.get("srcip"), record.get("agent", {}).get("name")
        user = data.get("dstuser") or data.get("srcuser")
        auth, logon = "SSH", "RemoteInteractive"
        stamp, provenance = record.get("timestamp"), "wazuh-manager-timestamp"
    if not source or not destination:
        raise ValueError("unresolved source/destination; no manager-host substitution")
    # Deployment roster aliases unify remote IPs and agent/computer hostnames.
    # This mapping is configuration, never inferred from scenario annotations.
    aliases = host_aliases or {}
    source, destination = aliases.get(source, source), aliases.get(destination, destination)
    micros, resolution = timestamp(stamp)
    native_id = record.get("id")
    manager = record.get("manager", {}).get("name", "unspecified-manager")
    external_id = f"{manager}:{native_id}" if native_id is not None else fallback_id
    return LiveEvent(
        environment_id=environment, producer_id=producer, external_event_id=external_id,
        event_time_us=micros, timestamp_resolution_us=resolution, clock_provenance=provenance,
        source_host=source, destination_host=destination, user=user,
        authentication_type=auth, logon_type=str(logon) if logon is not None else None,
        outcome=outcome, connector_version=CONNECTOR_VERSION,
        original_event_ref=f"wazuh:{external_id}", original_record=raw[:8192])
