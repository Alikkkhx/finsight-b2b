"""Local Trivy inventory: full findings, with a gate on fixable HIGH/CRITICAL issues."""

import argparse
import json
import re
import subprocess
import sys

from stack import ROOT, Stack

SCANNER = (
    "aquasec/trivy:0.76.1@sha256:790fd66d1697395d8693d1acaa1ea702406a20f109b6fc7bac8db623eca6c06c"
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="finsight-dev")
    parser.add_argument("--wsl")
    args = parser.parse_args()
    destination = ROOT / ".local/validation"
    destination.mkdir(parents=True, exist_ok=True)
    audit = destination / "image-audit.json"
    audit.write_text(json.dumps({"complete": False, "gate_passed": False}) + "\n")
    stack = Stack(args.project, args.wsl)
    directory = ROOT / ".local/security"
    directory.mkdir(parents=True, exist_ok=True)
    cache_volume = args.project + "_trivy_cache"
    temp_volume = args.project + "_trivy_temp"
    for volume in (cache_volume, temp_volume):
        stack.output(
            "volume", "create", "--label", "dev.finsight.checkout=" + stack.docker_root, volume
        )
        info = json.loads(stack.output("volume", "inspect", volume))[0]
        assert info["Labels"].get("dev.finsight.checkout") == stack.docker_root
    model = json.loads(stack.compose("config", "--format", "json", capture=True))
    images = sorted({service["image"] for service in model["services"].values()})
    results = []
    gate_count = 0
    for image in images:
        identity = json.loads(stack.output("image", "inspect", image))[0]["Id"]
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", identity)
        stem = identity.split(":")[1]
        archive = directory / (stem + ".tar")
        output = directory / (stem + ".json")
        docker_archive = stack.docker_root + "/.local/security/" + archive.name
        try:
            stack.docker("image", "save", "--output", docker_archive, identity)
            # docker save creates 0600 under the host UID. Container root with ALL
            # capabilities dropped cannot bypass that UID's permissions on Linux.
            archive.chmod(0o444)
            command = [
                "run",
                "--rm",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--memory",
                "2g",
                "-v",
                temp_volume + ":/tmp",
                "-v",
                docker_archive + ":/scan/image.tar:ro",
                "-v",
                cache_volume + ":/cache",
                SCANNER,
                "image",
                "--quiet",
                "--cache-dir",
                "/cache",
                "--scanners",
                "vuln",
                "--timeout",
                "10m",
                "--list-all-pkgs",
                "--format",
                "json",
                "--input",
                "/scan/image.tar",
            ]
            scan = subprocess.run(
                stack.prefix + ["docker", *command],
                cwd=ROOT,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=900,
            )
            if scan.returncode:
                # Scanner sees secret-free image archives only.
                (directory / "scan-error.log").write_text(scan.stderr, encoding="utf-8")
                # This container receives no application secrets, Docker socket or auth config.
                # Retain bounded diagnostics in CI, rather than losing them with its runner.
                diagnostic = scan.stderr.strip()[-8000:]
                audit.write_text(
                    json.dumps(
                        {
                            "complete": False,
                            "gate_passed": False,
                            "failed_image": image,
                            "scanner_diagnostic": diagnostic,
                        },
                        indent=2,
                    )
                    + "\n"
                )
                print(diagnostic, file=sys.stderr)
                raise RuntimeError("Image scanner failed; see .local/security/scan-error.log")
            raw_report = scan.stdout
            output.write_text(raw_report, encoding="utf-8")
            report = json.loads(raw_report)
            targets = report.get("Results", [])
            packages = sum(len(target.get("Packages", [])) for target in targets)
            assert targets and packages > 0, "Empty scanner inventory is not success"
            findings = []
            for target in targets:
                for issue in target.get("Vulnerabilities", []):
                    findings.append(
                        {
                            name: issue.get(name, "")
                            for name in (
                                "VulnerabilityID",
                                "PkgName",
                                "InstalledVersion",
                                "FixedVersion",
                                "Severity",
                                "Status",
                            )
                        }
                    )
            fixable = [
                issue
                for issue in findings
                if issue["Severity"] in ("HIGH", "CRITICAL") and issue["FixedVersion"]
            ]
            gate_count += len(fixable)
            results.append(
                {
                    "image": image,
                    "id": identity,
                    "packages": packages,
                    "fixable_high_critical": len(fixable),
                    "findings": findings,
                }
            )
            print(
                json.dumps(
                    {
                        "image": image,
                        "packages": packages,
                        "findings": len(findings),
                        "fixable_high_critical": len(fixable),
                    }
                ),
                flush=True,
            )
        finally:
            # Only our exact single exported image file, never a directory or data volume.
            assert archive.resolve().parent == directory.resolve()
            if archive.exists():
                # Windows maps chmod(0444) to read-only; clear it before unlinking.
                archive.chmod(0o600)
                archive.unlink()
    audit.write_text(
        json.dumps(
            {
                "scanner": SCANNER,
                "complete": True,
                "policy": "fixable HIGH/CRITICAL gate; full findings retained",
                "gate_passed": gate_count == 0,
                "images": results,
            },
            indent=2,
        )
        + "\n"
    )
    if gate_count:
        raise SystemExit("Fixable HIGH/CRITICAL image vulnerabilities require correction")


if __name__ == "__main__":
    main()
