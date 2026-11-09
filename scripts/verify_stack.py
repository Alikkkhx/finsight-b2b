"""Explicit owned local failure/recovery and optional browser acceptance."""

import argparse
import json
import os
import shutil
import subprocess

from stack import ROOT, Stack


def browser(state):
    executable = shutil.which("pnpm")
    if not executable:
        raise RuntimeError("Pinned pnpm is required for the browser suite")
    environment = dict(os.environ)
    environment["FINSIGHT_WEB_URL"] = "http://127.0.0.1:" + environment.get(
        "FINSIGHT_WEB_PORT", "3000"
    )
    environment["FINSIGHT_SMOKE_STATE"] = state
    subprocess.run(
        [executable, "check:web-e2e"], cwd=ROOT, env=environment, check=True, timeout=180
    )


def http(stack, state):
    stack.suite(
        "backend-check",
        "python",
        "-m",
        "pytest",
        "apps/api/tests/integration/stack_http.py",
        "-q",
        "-W",
        "error",
        "-p",
        "no:cacheprovider",
        state=state,
    )


def inspect(stack):
    default = json.loads(stack.compose("config", "--format", "json", capture=True))
    operator = json.loads(
        stack.compose("--profile", "operators", "config", "--format", "json", capture=True)
    )
    assert "bootstrap" not in default["services"], "Operator bootstrap started by default"
    provision = operator["services"]["bootstrap"]
    assert set(provision["networks"]) == {"database"}
    assert not provision.get("ports")
    assert provision["tty"] and provision["stdin_open"] and provision["read_only"]
    assert provision["secrets"] == [
        {"source": "migrator_password", "target": "db/migrator-password"}
    ]
    for service in ("api", "worker", "job-dispatcher", "web", "auth-edge"):
        assert operator["services"][service] == default["services"][service]
    assert set(default["services"]["web"]["networks"]) == {"backend"}
    assert set(default["services"]["auth-edge"]["networks"]) == {"backend", "edge"}
    assert default["networks"]["backend"]["internal"]
    assert set(default["services"]["job-dispatcher"]["networks"]) == {"database", "queue"}
    ids = stack.compose("ps", "-aq", capture=True).split()
    containers = json.loads(stack.output("inspect", *ids))
    expected = {
        "web",
        "auth-edge",
        "api",
        "worker",
        "job-dispatcher",
        "migrate",
        "postgres",
        "redis",
        "storage-core",
        "storage-s3",
    }
    found = set()
    for item in containers:
        service = item["Config"]["Labels"]["com.docker.compose.service"]
        if service not in expected:
            continue
        found.add(service)
        bindings = item["HostConfig"]["PortBindings"] or {}
        if service == "auth-edge":
            assert set(bindings) == {"3000/tcp"}
            assert all(port["HostIp"] == "127.0.0.1" for port in bindings["3000/tcp"])
        else:
            assert not bindings, "Sensitive service port published"
        if service in (
            "api",
            "worker",
            "job-dispatcher",
            "migrate",
            "web",
            "auth-edge",
            "storage-core",
            "storage-s3",
        ):
            assert item["Config"]["User"] not in ("", "root", "0")
            assert item["HostConfig"]["ReadonlyRootfs"] is True
            assert item["HostConfig"]["CapDrop"] == ["ALL"]
        mounts = [mount["Destination"] for mount in item["Mounts"]]
        if service in ("api", "worker"):
            assert "/run/secrets/db/runtime-password" in mounts
            assert not any("migrator" in mount or "postgres_password" in mount for mount in mounts)
        if service == "job-dispatcher":
            assert set(mounts) == {
                "/run/secrets/db/runtime-password",
                "/run/secrets/queue-password",
            }
        if service in ("web", "auth-edge"):
            assert not any("secret" in mount for mount in mounts)
        if service == "api":
            assert "/run/secrets/session-key" in mounts
        if service in ("worker", "web", "migrate"):
            assert "/run/secrets/session-key" not in mounts
        if service == "migrate":
            assert item["State"]["ExitCode"] == 0 and item["State"]["Status"] == "exited"
    assert found == expected


def scan_logs(stack):
    values = [path.read_text().strip() for path in (ROOT / ".local/db").glob("*-password")]
    values += [(ROOT / ".local/queue/queue-password").read_text().strip()]
    values += [(ROOT / ".local/auth/access-key").read_text().strip()]
    values += list(json.loads((ROOT / ".local/storage/credentials.json").read_text()).values())
    logs = stack.compose("logs", "--no-color", capture=True)
    assert not any(value in logs for value in values), "Credential material found in service logs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="finsight-dev")
    parser.add_argument("--wsl")
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    completed = []
    try:
        stack = Stack(args.project, args.wsl)
        inspect(stack)
        http(stack, "up")
        if args.browser:
            browser("up")
        completed.append("up")
        for service, state in (
            ("postgres", "db-down"),
            ("redis", "redis-down"),
            ("storage-s3", "s3-down"),
            ("api", "api-down"),
        ):
            stack.compose("stop", service)
            try:
                http(stack, state)
                if args.browser:
                    browser(state)
                completed.append(state)
            finally:
                stack.compose("up", "-d", "--wait", "--wait-timeout", "180", service)
            http(stack, "up")
        if args.browser:
            browser("up")
        stack.suite("queue-check")
        stack.suite("storage-check")
        scan_logs(stack)
        result = {
            "passed": True,
            "states": completed,
            "recovery": True,
            "secret_values_in_logs": False,
        }
    except Exception:
        result = {"passed": False, "states": completed}
        raise
    finally:
        destination = ROOT / ".local/validation"
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "stack.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
