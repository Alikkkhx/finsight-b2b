"""Real browser against an owned one-off loopback API; no permanent public API port."""

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from stack import ROOT, Stack


def fixture_command(stack, *args):
    return stack.compose(
        "--profile",
        "checks",
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "backend-check",
        "python",
        "apps/api/tests/integration/auth_fixture.py",
        *args,
        capture=True,
    )


def owned_container(stack, name):
    item = json.loads(stack.output("inspect", name))[0]
    labels = item["Config"]["Labels"]
    assert labels["com.docker.compose.project"] == stack.project
    assert labels["com.docker.compose.service"] == "api"
    assert labels["com.docker.compose.project.working_dir"] == stack.docker_root
    assert labels["com.docker.compose.oneoff"].lower() == "true"
    return item


def run(stack):
    executable = shutil.which("pnpm")
    if not executable:
        raise RuntimeError("Pinned pnpm is required")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    name = f"{stack.project}-auth-smoke-{secrets.token_hex(6)}"
    fixture, private_file, started = None, None, False
    result = {"passed": False, "fixture_removed": False, "container_stopped": False}

    def stage(value):
        result["stage"] = value
        print("Auth browser: " + value, flush=True)

    try:
        stage("launch")
        stack.compose(
            "run",
            "--rm",
            "--no-deps",
            "-d",
            "--name",
            name,
            "--publish",
            f"127.0.0.1:{port}:8000",
            "-e",
            f"FINSIGHT_AUTH_PUBLIC_ORIGIN={origin}",
            "-e",
            "FINSIGHT_AUTH_INSECURE_LOCAL=true",
            "api",
            capture=True,
        )
        started = True
        stage("binding")
        bindings = owned_container(stack, name)["HostConfig"]["PortBindings"]
        assert bindings == {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]}
        # Docker does not activate published ports on an internal-only container.
        # Connect ONLY our disposable test API; canonical API networks stay private.
        model = json.loads(stack.compose("config", "--format", "json", capture=True))
        edge = model["networks"]["edge"]["name"]
        network = json.loads(stack.output("network", "inspect", edge))[0]
        assert not network["Internal"]
        assert network["Labels"]["com.docker.compose.project"] == stack.project
        assert network["Labels"]["com.docker.compose.network"] == "edge"
        stack.docker("network", "connect", edge, name, capture=True)
        assert (
            owned_container(stack, name)["NetworkSettings"]["Ports"]["8000/tcp"]
            == bindings["8000/tcp"]
        )
        stage("health")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 60
        while True:
            try:
                with opener.open(origin + "/health/live", timeout=2) as response:
                    assert response.status == 200
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise RuntimeError("Owned API did not start") from None
                time.sleep(0.2)
        stage("fixture")
        fixture = json.loads(fixture_command(stack, "create"))
        # This directory inherits the same private ACL as the local signing key on Windows.
        directory = ROOT / ".local/auth"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="browser-",
            suffix=".json",
            dir=directory,
            delete=False,
        ) as stream:
            private_file = Path(stream.name)
            json.dump(fixture, stream)
        private_file.chmod(0o600)
        environment = dict(os.environ)
        environment["FINSIGHT_AUTH_URL"] = origin
        environment["FINSIGHT_AUTH_FIXTURE"] = str(private_file)
        environment["FINSIGHT_WEB_URL"] = "http://127.0.0.1:" + environment.get(
            "FINSIGHT_WEB_PORT", "3000"
        )
        stage("browser")
        subprocess.run(
            [executable, "check:web-auth-e2e"],
            cwd=ROOT,
            env=environment,
            check=True,
            timeout=180,
        )
        result["passed"] = True
    finally:
        try:
            if fixture:
                fixture_command(
                    stack, "remove", fixture["organization_id"], fixture["organization_slug"]
                )
                result["fixture_removed"] = True
        finally:
            if private_file:
                private_file.unlink(missing_ok=True)
            try:
                if started:
                    owned_container(stack, name)
                    stack.docker("stop", name, capture=True)
                    result["container_stopped"] = True
            finally:
                path = ROOT / ".local/validation/auth-browser.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                result["passed"] = all(
                    result[key] for key in ("passed", "fixture_removed", "container_stopped")
                )
                path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    assert result["passed"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="finsight-dev")
    parser.add_argument("--wsl")
    args = parser.parse_args()
    try:
        run(Stack(args.project, args.wsl))
    except Exception:
        raise SystemExit(
            "Auth browser verification failed; inspect sanitized validation report"
        ) from None


if __name__ == "__main__":
    main()
