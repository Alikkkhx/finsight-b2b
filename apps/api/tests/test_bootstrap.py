"""Offline bootstrap contracts and secure terminal boundaries; no fake production accounts."""

import getpass
import subprocess
import sys
import warnings
from pathlib import Path

import pytest
from app.modules.auth.bootstrap import cli
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from pydantic import SecretStr, ValidationError

ROOT = Path(__file__).resolve().parents[3]
OPTIONS = [
    "--organization-slug",
    "demo-bank",
    "--organization-name",
    "Demo Bank",
    "--admin-email",
    "admin@example.com",
]


def spec(**changes):
    return BootstrapSpec(
        **(
            dict(
                organization_slug="demo-bank",
                organization_name="Demo Bank",
                admin_email="admin@example.com",
            )
            | changes
        )
    )


def test_bootstrap_spec_is_frozen_canonical_and_not_a_credential_repr():
    value = spec(organization_name="  Банк 'Демо'  ", admin_email=" Admin@Example.COM ")
    assert value.organization_name == "Банк 'Демо'" and value.admin_email == "admin@example.com"
    assert "admin@" not in repr(value) and "Демо" not in repr(value)
    assert BootstrapSpec.model_validate_json(value.model_dump_json()) == value
    with pytest.raises(ValidationError):
        value.admin_email = "other@example.com"


@pytest.mark.parametrize(
    "changes",
    [
        {"organization_slug": "Demo"},
        {"organization_slug": "-demo"},
        {"organization_slug": "a--b"},
        {"organization_slug": "demo\n"},
        {"organization_slug": "a" * 64},
        {"organization_slug": "demo';DROP TABLE app.users;--"},
        {"organization_name": " "},
        {"organization_name": "a" * 256},
        {"organization_name": "Bank\nadmin"},
        {"organization_name": "Bank\x1b[0m"},
        {"organization_name": "Bank\u202eevil"},
        {"admin_email": "not-an-email"},
        {"admin_email": "Иван@example.com"},
        {"roles": ("organization_admin",)},
        {"organization_id": "untrusted-id"},
        {"status": "active"},
        {"password": "synthetic-private-password-marker"},
        {"password_hash": "synthetic-hash-marker"},
    ],
)
def test_bad_or_privilege_expanding_spec_is_rejected_without_input_echo(changes):
    with pytest.raises(ValidationError) as error:
        spec(**changes)
    assert "synthetic-private-password-marker" not in str(error.value)
    assert "synthetic-hash-marker" not in str(error.value)


@pytest.mark.parametrize("entry", ["module", "helper"])
def test_help_and_invalid_argv_are_safe_without_database_or_terminal(entry):
    prefix = (
        [sys.executable, "-m", "app.bootstrap"]
        if entry == "module"
        else [sys.executable, str(ROOT / "scripts/bootstrap_organization.py")]
    )
    directory = ROOT / "apps/api" if entry == "module" else ROOT
    result = subprocess.run(
        prefix + ["--help"], cwd=directory, capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 0 and "--organization-slug" in result.stdout
    assert "--password" not in result.stdout
    marker = "synthetic-password-argv-marker"
    for args in (
        OPTIONS + ["--password", marker],
        OPTIONS + ["--organization-id", marker],
        ["--unknown", marker],
        OPTIONS,
    ):
        result = subprocess.run(
            prefix + args, cwd=directory, capture_output=True, text=True, timeout=10
        )
        assert result.returncode == 2
        assert marker not in result.stdout + result.stderr
        assert "Traceback" not in result.stdout + result.stderr
        assert "Admin password:" not in result.stdout + result.stderr


def test_hidden_input_confirmation_preserves_exact_unicode_and_never_prints(monkeypatch, capsys):
    monkeypatch.setattr(cli, "require_terminal", lambda: None)
    entered = iter([" Синтетический пароль №123 "] * 2)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *a, **k: next(entered))
    result = cli.read_password()
    assert (
        isinstance(result, SecretStr) and result.get_secret_value() == " Синтетический пароль №123 "
    )
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("case", ["mismatch", "warning", "eof", "interrupt"])
def test_prompt_failures_never_initialize_database_or_expose_password(monkeypatch, capsys, case):
    marker = "synthetic-terminal-password-marker"
    monkeypatch.setattr(cli, "require_terminal", lambda: None)

    def no_database(*args):
        raise AssertionError("Database must not be initialized on prompt failure")

    monkeypatch.setattr(cli, "database_engine", no_database)
    entered = iter([marker, marker + "different"])

    def prompt(*args, **kwargs):
        if case == "warning":
            warnings.warn("synthetic fallback", getpass.GetPassWarning)
            raise AssertionError("Insecure fallback must never be read")
        if case == "eof":
            raise EOFError()
        if case == "interrupt":
            raise KeyboardInterrupt()
        return next(entered)

    monkeypatch.setattr(cli.getpass, "getpass", prompt)
    assert cli.main(OPTIONS) == (130 if case in ("eof", "interrupt") else 2)
    output = capsys.readouterr()
    assert marker not in output.out + output.err and "Traceback" not in output.err
