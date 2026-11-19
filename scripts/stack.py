"""Owned local Compose entry point; never removes volumes or rotates credentials."""

import argparse
import json
import os
import re
import runpy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Stack:
    def __init__(self, project: str, wsl: str | None = None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", project):
            raise ValueError("Invalid local project name")
        self.project = project
        self.prefix = []
        self.docker_root = str(ROOT)
        web_port = os.environ.get("FINSIGHT_WEB_PORT")
        if web_port is not None and (
            not web_port.isascii() or not web_port.isdecimal() or not 1 <= int(web_port) <= 65535
        ):
            raise ValueError("Invalid local web port")
        docker_host = os.environ.get("DOCKER_HOST", "")
        if wsl:
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", wsl):
                raise ValueError("Invalid WSL distribution")
            self.docker_root = subprocess.check_output(
                ["wsl", "-d", wsl, "--exec", "wslpath", "-a", ROOT.as_posix()],
                text=True,
                encoding="utf-8",
            ).strip()
            self.prefix = ["wsl", "-d", wsl, "--cd", self.docker_root, "--exec"]
            host = subprocess.run(
                self.prefix + ["printenv", "DOCKER_HOST"], capture_output=True, text=True
            )
            docker_host = host.stdout.strip()
            if web_port is not None:
                # WSL does not automatically inherit arbitrary Windows environment variables.
                # Forward only this validated, non-secret Compose input, without a shell.
                self.prefix += ["env", "FINSIGHT_WEB_PORT=" + web_port]
        if docker_host and not docker_host.startswith(("unix://", "npipe://")):
            raise ValueError("Only an owned local Docker socket is supported")
        context = json.loads(self.output("context", "inspect"))[0]
        endpoint = context["Endpoints"]["docker"]["Host"]
        if not endpoint.startswith(("unix://", "npipe://")):
            raise ValueError("Remote Docker contexts are not supported")
        ids = self.output(
            "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"
        ).split()
        if ids:
            for container in json.loads(self.output("inspect", *ids)):
                owner = container["Config"]["Labels"].get("com.docker.compose.project.working_dir")
                if owner != self.docker_root:
                    raise ValueError("Compose project belongs to another checkout")

    def docker(self, *args, capture=False, timeout=1800):
        result = subprocess.run(
            self.prefix + ["docker", *args],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            capture_output=capture,
            timeout=timeout,
        )
        if result.returncode:
            # Never turn command stderr, config or driver payload into an exception message.
            raise RuntimeError("Local Docker operation failed")
        return result.stdout if capture else ""

    def output(self, *args):
        return self.docker(*args, capture=True)

    def compose(self, *args, capture=False):
        return self.docker("compose", "-p", self.project, *args, capture=capture)

    def suite(self, service: str, *command, state: str | None = None):
        args = ["--profile", "checks", "run", "--rm", "--no-deps"]
        if state:
            args += ["-e", f"FINSIGHT_SMOKE_STATE={state}"]
        self.compose(*args, service, *command)


def parser():
    result = argparse.ArgumentParser()
    result.add_argument("command", choices=("init", "up", "check", "stop"))
    result.add_argument("--project", default="finsight-dev")
    result.add_argument("--wsl")
    return result


def main():
    args = parser().parse_args()
    try:
        if args.command in ("init", "up"):
            runpy.run_path(str(ROOT / "scripts/init_local.py"), run_name="__main__")
        if args.command == "init":
            return
        stack = Stack(args.project, args.wsl)
        if args.command == "up":
            stack.compose("config", "--quiet")
            stack.compose("up", "--build", "-d", "--wait", "--wait-timeout", "180")
        elif args.command == "check":
            stack.compose(
                "--profile", "checks", "build", "backend-check", "queue-check", "storage-check"
            )
            for service in ("backend-check", "queue-check", "storage-check"):
                stack.suite(service)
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
                state="up",
            )
            stack.suite(
                "backend-check",
                "python",
                "-m",
                "pytest",
                "apps/api/tests/integration/auth_http.py",
                "apps/api/tests/integration/dataset_upload_http.py",
                "apps/api/tests/integration/dataset_preview_http.py",
                "apps/api/tests/integration/dataset_mapping_http.py",
                "apps/api/tests/integration/release_validation_http.py",
                "apps/api/tests/integration/release_publication_http.py",
                "apps/api/tests/integration/jobs_http.py",
                "apps/api/tests/integration/staff_http.py",
                "-q",
                "-W",
                "error",
                "-p",
                "no:cacheprovider",
            )
            stack.suite(
                "backend-check",
                "python",
                "-m",
                "pytest",
                "apps/api/tests/integration/bootstrap_terminal.py",
                "-q",
                "-W",
                "error",
                "-p",
                "no:cacheprovider",
            )
            stack.suite(
                "backend-check",
                "python",
                "-m",
                "pytest",
                "apps/api/tests/integration/jobs_worker.py",
                "-q",
                "-W",
                "error",
                "-p",
                "no:cacheprovider",
            )
            # Imports the real runtime entry point without provisioning an operator account.
            stack.compose(
                "--profile", "operators", "run", "--rm", "--no-deps", "-T", "bootstrap", "--help"
            )
            stack.compose(
                "exec",
                "-T",
                "api",
                "python",
                "-c",
                "from app.modules.auth.sessions.config import load_codec; "
                "assert len(load_codec().key.get_secret_value()) == 32; "
                "print('Session signing key factory: loaded in API runtime')",
            )
        else:
            stack.compose("stop")
    except Exception:
        raise SystemExit(
            "Local stack operation failed; check the owned Docker service/configuration"
        ) from None


if __name__ == "__main__":
    main()
