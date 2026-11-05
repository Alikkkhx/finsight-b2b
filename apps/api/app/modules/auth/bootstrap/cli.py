"""Interactive operator entry: hidden password input, safe errors and UUID-only output."""

import argparse
import getpass
import hmac
import json
import sys
import warnings
from dataclasses import asdict

from pydantic import SecretStr, ValidationError

from app.db.connection import database_engine
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import (
    BootstrapConflict,
    BootstrapError,
    BootstrapInputError,
    bootstrap_organization,
)


class BootstrapUsageError(ValueError):
    pass


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes unknown argument values, including an attempted --password.
        raise BootstrapUsageError("Invalid bootstrap arguments")


def build_parser(*, local: bool = False) -> SafeParser:
    parser = SafeParser(
        prog="finsight-bootstrap",
        allow_abbrev=False,
        description="Operator-only creation of a NEW organization and first admin",
    )
    parser.add_argument("--organization-slug", required=True)
    parser.add_argument("--organization-name", required=True)
    parser.add_argument("--admin-email", required=True)
    if local:
        parser.add_argument("--project", default="finsight-dev")
        parser.add_argument("--wsl")
    return parser


def spec_from_args(args) -> BootstrapSpec:
    return BootstrapSpec(
        organization_slug=args.organization_slug,
        organization_name=args.organization_name,
        admin_email=args.admin_email,
    )


def require_terminal() -> None:
    if not (
        getattr(sys.stdin, "isatty", lambda: False)()
        and getattr(sys.stderr, "isatty", lambda: False)()
    ):
        raise BootstrapUsageError("A terminal with hidden password input is required")


def read_password() -> SecretStr:
    require_terminal()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        first = getpass.getpass("Admin password: ", stream=sys.stderr)
        second = getpass.getpass("Confirm admin password: ", stream=sys.stderr)
    if not hmac.compare_digest(first.encode("utf-8"), second.encode("utf-8")):
        raise BootstrapUsageError("Passwords do not match")
    return SecretStr(first)


def main(argv: list[str] | None = None) -> int:
    engine = None
    try:
        spec = spec_from_args(build_parser().parse_args(argv))
        password = read_password()
        engine = database_engine("migrator")
        result = bootstrap_organization(engine, spec, password)
        # Print only after commit. No email, name, password, PHC hash or DB error text.
        print(json.dumps({"status": "created", **{k: str(v) for k, v in asdict(result).items()}}))
        return 0
    except SystemExit as error:
        return int(error.code or 0)
    except BootstrapConflict:
        print("Organization already exists; bootstrap made no changes", file=sys.stderr)
        return 3
    except BootstrapUsageError:
        print("Invalid arguments or hidden terminal input; see --help", file=sys.stderr)
        return 2
    except BootstrapInputError, ValidationError, ValueError, getpass.GetPassWarning:
        print("Invalid bootstrap input", file=sys.stderr)
        return 2
    except EOFError, KeyboardInterrupt:
        print("Bootstrap cancelled; no success confirmed", file=sys.stderr)
        return 130
    except BootstrapError, OSError, RuntimeError:
        print("Bootstrap did not confirm success; check the operator environment", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
