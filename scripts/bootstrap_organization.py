"""Run the interactive operator container on the checkout-owned local Docker engine."""

import subprocess
import sys

from stack import ROOT, Stack

sys.path.insert(0, str(ROOT / "apps/api"))

from app.modules.auth.bootstrap.cli import (
    BootstrapUsageError,
    build_parser,
    require_terminal,
    spec_from_args,
)
from pydantic import ValidationError


def main(argv=None) -> int:
    try:
        args = build_parser(local=True).parse_args(argv)
        spec = spec_from_args(args)
        require_terminal()
        stack = Stack(args.project, args.wsl)
        # Reuse Stack's checked context/prefix, but preserve the CLI's conflict/cancel exit code.
        command = stack.prefix + [
            "docker",
            "compose",
            "-p",
            stack.project,
            "--profile",
            "operators",
            "run",
            "--rm",
            "bootstrap",
            "--organization-slug",
            spec.organization_slug,
            "--organization-name",
            spec.organization_name,
            "--admin-email",
            spec.admin_email,
        ]
        return subprocess.run(command, cwd=ROOT, timeout=1800).returncode
    except SystemExit as error:
        return int(error.code or 0)
    except BootstrapUsageError, ValidationError, ValueError:
        print("Invalid arguments or hidden terminal input; see --help", file=sys.stderr)
        return 2
    except EOFError, KeyboardInterrupt:
        print("Bootstrap cancelled; no success confirmed", file=sys.stderr)
        return 130
    except RuntimeError, OSError, subprocess.TimeoutExpired:
        print("Bootstrap did not confirm success; check the operator environment", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
