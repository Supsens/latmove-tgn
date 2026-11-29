"""Real SSH -> Wazuh -> frozen scorer integration on an isolated cloud lab network."""

import argparse
import contextlib
import hashlib
import json
import os
import secrets
import subprocess
import time
from pathlib import Path

import httpx

from latmove_tgn.connectors.forwarder import ArchiveForwarder
from latmove_tgn.training.cloud_guard import require_cloud

HOSTS = ["phase2-host-a", "phase2-host-b", "phase2-host-c"]
NETWORK = "phase2-lab-session01"


def command(*args, **kwargs):
    options = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **kwargs}
    try:
        return subprocess.run(args, check=True, text=True, **options).stdout
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"{args[:3]} failed:\n{error.stdout}\n{error.stderr}") from error


def run(bundle: Path, output: Path):
    require_cloud()
    output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[2]
    write_token, read_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    # Only an environment file under runtime contains secrets, never the evidence folder.
    environment = {**os.environ, "LATMOVE_BUNDLE": str(bundle),
                   "LATMOVE_JOURNAL": str(output / "stream.sqlite"),
                   "LATMOVE_ENVIRONMENT": "cloud-development-session01",
                   "LATMOVE_WRITE_TOKEN": write_token, "LATMOVE_READ_TOKEN": read_token,
                   "LATMOVE_MODE": "live"}
    service_log = (output / "service.log").open("w")
    service = subprocess.Popen([
        os.sys.executable, "-m", "uvicorn", "latmove_tgn.api.live_app:create_app", "--factory",
        "--host", "127.0.0.1", "--port", "8014", "--workers", "1"],
        env=environment, stdout=service_log, stderr=subprocess.STDOUT)
    created = []
    network_created = False
    forwarder = None
    started = time.time()
    try:
        with httpx.Client(timeout=15) as client:
            for _ in range(60):
                try:
                    if client.get("http://127.0.0.1:8014/live/health", headers={
                            "Authorization": f"Bearer {read_token}"}).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("scorer failed to become ready")
            command("docker", "network", "create", "--subnet", "172.30.42.0/24", NETWORK)
            network_created = True
            command("docker", "pull", "wazuh/wazuh-manager:4.9.2", timeout=600)
            command("docker", "build", "-t", "phase2-ssh-endpoint:v1",
                    str(root / "demo/live-lab"), timeout=600)
            logs = output / "wazuh-logs"
            logs.mkdir()
            command("docker", "run", "-d", "--name", "phase2-manager", "--hostname",
                    "phase2-manager", "--network", NETWORK, "--ip", "172.30.42.2",
                    "-v", f"{logs}:/var/ossec/logs",
                    "-v", str(root / "demo/live-lab/manager.conf")
                    + ":/wazuh-config-mount/etc/ossec.conf:ro",
                    "wazuh/wazuh-manager:4.9.2")
            created.append("phase2-manager")
            aliases = {}
            password = secrets.token_urlsafe(24)
            for index, host in enumerate(HOSTS, 11):
                ip = f"172.30.42.{index}"
                aliases[ip] = host
                command("docker", "run", "-d", "--name", host, "--hostname", host,
                        "--network", NETWORK, "--ip", ip, "-e", f"LAB_PASSWORD={password}",
                        "phase2-ssh-endpoint:v1")
                created.append(host)
            (output / "host-map.json").write_text(json.dumps(aliases, indent=2))
            for _ in range(120):
                agents = command("docker", "exec", "phase2-manager",
                                 "/var/ossec/bin/agent_control", "-l")
                if all(any(f"Name: {host}," in row and "Active" in row
                           for row in agents.splitlines()) for host in HOSTS):
                    break
                time.sleep(2)
            else:
                raise RuntimeError("Wazuh agents did not enroll/become active")
            (output / "agent-status.txt").write_text(agents)
            for host in HOSTS:
                command("docker", "exec", host, "runuser", "-u", "lab", "--",
                        "ssh-keygen", "-q", "-t", "ed25519", "-N", "",
                        "-f", "/home/lab/.ssh/id_ed25519")
            public_keys = "".join(command("docker", "exec", host, "cat",
                                          "/home/lab/.ssh/id_ed25519.pub") for host in HOSTS)
            for host in HOSTS:
                command("docker", "exec", "-i", host, "bash", "-c",
                        "cat > /home/lab/.ssh/authorized_keys; "
                        "chown lab:lab /home/lab/.ssh/authorized_keys; "
                        "chmod 600 /home/lab/.ssh/authorized_keys", input=public_keys)
            scenarios = [(HOSTS[0], HOSTS[1], "ordinary-login", True),
                         (HOSTS[0], HOSTS[2], "benign-administrator-fanout", True),
                         (HOSTS[0], HOSTS[1], "failed-login-control", False),
                         (HOSTS[0], HOSTS[1], "controlled-multihost-use", True),
                         (HOSTS[1], HOSTS[2], "controlled-multihost-use", True)]
            annotations = []
            for source, destination, scenario, success in scenarios:
                before = time.time_ns()
                ssh = ["ssh", "-o", "StrictHostKeyChecking=accept-new",
                       "-o", "ConnectTimeout=10", "-o", "NumberOfPasswordPrompts=1"]
                if not success:
                    ssh = ["sshpass", "-p", "deliberately-wrong-lab-password", *ssh,
                           "-o", "PubkeyAuthentication=no",
                           "-o", "PreferredAuthentications=password"]
                result = subprocess.run(["docker", "exec", source, "runuser", "-u", "lab", "--",
                                         *ssh, f"lab@{destination}", "true"],
                                        capture_output=True, text=True, timeout=20)
                annotations.append({"source": source, "destination": destination,
                                    "scenario": scenario, "expected_success": success,
                                    "start_time_ns": before, "end_time_ns": time.time_ns(),
                                    "returncode": result.returncode, "stderr": result.stderr})
                if (result.returncode == 0) != success:
                    raise RuntimeError(f"SSH control did not produce expected outcome: {scenario}")
                time.sleep(2)
            # Intent annotations remain outside the inference/archive payload.
            (output / "annotations.json").write_text(json.dumps(annotations, indent=2))
            archive = logs / "archives/archives.json"
            for _ in range(60):
                if archive.exists() and archive.stat().st_size:
                    break
                time.sleep(1)
            forwarder = ArchiveForwarder(archive, output / "forwarder.sqlite",
                                         "http://127.0.0.1:8014", write_token,
                                         "cloud-development-session01", "wazuh-cloud-manager01",
                                         host_aliases=aliases)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if not forwarder.step():
                    time.sleep(.2)
            time.sleep(3)
            headers = {"Authorization": f"Bearer {read_token}"}
            health = client.get("http://127.0.0.1:8014/live/health", headers=headers).json()
            decisions = client.get("http://127.0.0.1:8014/live/decisions?limit=1000",
                                   headers=headers).json()
            (output / "decisions.json").write_text(json.dumps(decisions, indent=2))
            if not decisions or health["counts"].get("scored", 0) < 5:
                raise RuntimeError("fewer than five real authentication decisions were scored")
            if not any(d["source_host"] == HOSTS[1] and d["destination_host"] == HOSTS[2]
                       for d in decisions):
                raise RuntimeError("host aliases did not preserve the B -> C transition")
            receipt = {"status": "passed", "session": "cloud-development-session01",
                       "split": "development", "started_at": started, "finished_at": time.time(),
                       "health": health, "decisions": len(decisions),
                       "manager_image": command("docker", "image", "inspect",
                                                "wazuh/wazuh-manager:4.9.2", "--format", "{{.Id}}"),
                       "endpoint_image": command("docker", "image", "inspect",
                                                 "phase2-ssh-endpoint:v1", "--format", "{{.Id}}"),
                       "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                       "claim": "real SSH/Wazuh integration; no detection-efficacy claim"}
            (output / "receipt.json").write_text(json.dumps(receipt, indent=2))
    finally:
        if forwarder:
            forwarder.close()
        for container in reversed(created):
            with contextlib.suppress(subprocess.SubprocessError, ValueError, RuntimeError):
                (output / f"{container}.log").write_text(
                    command("docker", "logs", container, stderr=subprocess.STDOUT))
            subprocess.run(["docker", "rm", "-f", container], capture_output=True)
        if network_created:
            subprocess.run(["docker", "network", "rm", NETWORK], capture_output=True)
        service.terminate()
        try:
            service.wait(timeout=15)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()
        service_log.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.bundle, args.output)
