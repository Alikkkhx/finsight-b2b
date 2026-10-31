"""Check the installed Python toolchain and private workspace manifests, not an app."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


root_project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
projects = [root_project]
python_pin = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
python_actual = ".".join(map(str, sys.version_info[:3]))
check(python_actual == python_pin, f"Expected Python {python_pin}; running {python_actual}")
minor = ".".join(python_pin.split(".")[:2])
major_number, minor_number = map(int, minor.split("."))
python_range = f">={minor},<{major_number}.{minor_number + 1}"
check(root_project["project"]["requires-python"] == python_range, "Root Python range drift")

uv_pin = root_project["tool"]["uv"]["required-version"]
check(re.fullmatch(r"==\d+\.\d+\.\d+", uv_pin) is not None, "uv must be exactly pinned")
uv_result = subprocess.run(["uv", "--version"], check=True, capture_output=True, text=True)
uv_actual = uv_result.stdout.split()[1]
check(uv_pin == f"=={uv_actual}", f"Expected uv {uv_pin}; running {uv_actual}")

for member in root_project["tool"]["uv"]["workspace"]["members"]:
    project = tomllib.loads((ROOT / member / "pyproject.toml").read_text(encoding="utf-8"))
    check(project["project"]["requires-python"] == python_range, f"Python range drift: {member}")
    projects.append(project)

for project in projects:
    dependencies = list(project["project"]["dependencies"])
    for group in project.get("dependency-groups", {}).values():
        dependencies.extend(group)
    for dependency in dependencies:
        check(
            isinstance(dependency, str)
            and re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9,._-]+\])?==\d+\.\d+\.\d+",
                dependency,
            )
            is not None,
            f"Direct Python dependency must be exact: {dependency}",
        )

for path in ("package.json", "apps/web/package.json", "packages/contracts/package.json"):
    manifest = json.loads((ROOT / path).read_text(encoding="utf-8"))
    check(manifest.get("private") is True, f"Workspace must be private: {path}")
    for group in ("dependencies", "devDependencies"):
        for name, version in manifest.get(group, {}).items():
            check(
                re.fullmatch(r"\d+\.\d+\.\d+", version) is not None
                or version.startswith("workspace:"),
                f"Direct dependency must be exact or workspace-linked: {path}: {name}",
            )

print(json.dumps({"python": python_actual, "uv": uv_actual, "failures": failures}, indent=2))
sys.exit(1 if failures else 0)
