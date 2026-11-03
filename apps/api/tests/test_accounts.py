"""Account primitives on the production crypto profile, without DB/network dependencies."""

import json
import socket
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.modules.auth.emails import normalize_email
from app.modules.auth.models import User
from app.modules.auth.passwords import hash_password, verify_password
from app.modules.auth.schemas import UserSummary
from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import HashingError, VerificationError
from argon2.low_level import hash_secret


def test_password_profile_random_salt_and_library_interoperability(caplog, capsys):
    value = "Synthetic password for unit tests"
    first, second = hash_password(value), hash_password(value)
    assert first != second
    parameters = extract_parameters(first)
    assert (parameters.type, parameters.version) == (Type.ID, 19)
    assert (parameters.memory_cost, parameters.time_cost, parameters.parallelism) == (65536, 3, 4)
    assert (parameters.salt_len, parameters.hash_len) == (16, 32)
    assert PasswordHasher().verify(first, value)
    assert verify_password(value, first)
    assert not verify_password("A different valid test password", first)
    assert value not in first
    assert not caplog.records
    assert capsys.readouterr().out == ""


def test_verifier_accepts_an_independent_low_level_hash():
    value = "Independent interoperability test"
    # Fixed salt is only an interoperability fixture, never passed to app hashing.
    encoded = hash_secret(value.encode(), b"independent-salt", 3, 65536, 4, 32, Type.ID).decode()
    assert verify_password(value, encoded)


@pytest.mark.parametrize("value", ["x" * 15, "я" * 128, "  пароль сотрудника  ", "🔐" * 15])
def test_password_unicode_and_length_boundaries_are_preserved(value):
    encoded = hash_password(value)
    assert verify_password(value, encoded)
    assert not verify_password(value + "x", encoded)
    if value.strip() != value:
        assert not verify_password(value.strip(), encoded)


def test_password_does_not_normalize_unicode():
    composed = "é" * 15
    decomposed = "e\u0301" * 15
    encoded = hash_password(composed)
    assert verify_password(composed, encoded)
    assert not verify_password(decomposed, encoded)


@pytest.mark.parametrize(
    "invalid", [None, b"bytes are not text", "", "x" * 14, "x" * 129, "\ud800" * 15]
)
def test_invalid_password_is_bounded_before_crypto(monkeypatch, invalid):
    def unexpected(*args, **kwargs):
        pytest.fail("Crypto must not run for invalid input")

    monkeypatch.setattr(PasswordHasher, "hash", unexpected)
    monkeypatch.setattr(PasswordHasher, "verify", unexpected)
    with pytest.raises(ValueError, match="valid Unicode characters") as error:
        hash_password(invalid)
    assert "bytes are not text" not in str(error.value)
    assert not verify_password(invalid, "$argon2id$invalid")


@pytest.mark.parametrize(
    "encoded",
    [
        None,
        b"not text",
        "",
        "raw password",
        "$argon2id$" + "x" * 10000,
        "$argon2id$v=19$m=999999999,t=99999,p=999$" + "A" * 22 + "$" + "A" * 43,
        "$argon2i$v=19$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43,
        "$argon2id$v=16$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43,
        "$argon2id$v=19$m=65536,t=3,p=4$" + "!" * 22 + "$" + "A" * 43,
    ],
)
def test_malformed_or_hostile_hash_never_reaches_crypto(monkeypatch, encoded):
    def unexpected(*args, **kwargs):
        pytest.fail("Hostile PHC parameters must not reach crypto")

    monkeypatch.setattr(PasswordHasher, "verify", unexpected)
    assert not verify_password("Synthetic valid password", encoded)


def test_hashing_failure_is_sanitized(monkeypatch):
    def fail(*args, **kwargs):
        raise HashingError("private marker")

    monkeypatch.setattr(PasswordHasher, "hash", fail)
    with pytest.raises(RuntimeError, match="unavailable") as error:
        hash_password("Synthetic valid password")
    assert "private marker" not in str(error.value)
    assert error.value.__suppress_context__


def test_well_formed_incorrect_digest_returns_false():
    encoded = "$argon2id$v=19$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43
    assert not verify_password("Synthetic valid password", encoded)


def test_verification_failure_does_not_log_private_details(monkeypatch, caplog, capsys):
    encoded = hash_password("Synthetic valid password")

    def fail(*args, **kwargs):
        raise VerificationError("private credential marker")

    monkeypatch.setattr(PasswordHasher, "verify", fail)
    assert not verify_password("Synthetic valid password", encoded)
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""
    assert not caplog.records


@pytest.mark.parametrize(
    "value,expected",
    [
        (" Analyst@EXAMPLE.COM ", "analyst@example.com"),
        ("\tFirst.Last+Risk@example.com\r\n", "first.last+risk@example.com"),
        ("a_b@example.com", "a_b@example.com"),
        ("o'hara@example.com", "o'hara@example.com"),
    ],
)
def test_email_normalization_is_offline_and_case_insensitive(monkeypatch, value, expected):
    def unexpected(*args, **kwargs):
        pytest.fail("Account syntax validation must not access network")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected)
    monkeypatch.setattr(socket, "socket", unexpected)
    assert normalize_email(value) == expected
    assert normalize_email(expected) == expected


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        b"a@example.com",
        "",
        "without-at",
        "a@@example.com",
        "a..b@example.com",
        "a b@example.com",
        "Имя@example.com",
        "a@пример.kz",
        '"quoted"@example.com',
        "Analyst <a@example.com>",
        "a@[127.0.0.1]",
        "a@example.com\nBcc:b@example.com",
        "a" * 65 + "@example.com",
        "a" * 321,
    ],
)
def test_invalid_email_does_not_disclose_input(invalid):
    with pytest.raises(ValueError) as error:
        normalize_email(invalid)
    assert str(error.value) == "Invalid account email"


def test_safe_summary_excludes_credential_even_with_extra_input():
    record = User(
        id=uuid4(),
        organization_id=uuid4(),
        normalized_email="analyst@example.com",
        password_hash="private hash marker",
        status="inactive",
        authorization_version=1,
        created_at=datetime.now(UTC),
    )
    summary = UserSummary.model_validate(record)
    expected = {"id", "organization_id", "normalized_email", "status", "created_at"}
    assert set(summary.model_dump()) == expected
    assert "private hash marker" not in summary.model_dump_json()
    assert "analyst@example.com" not in repr(summary)
    assert "private hash marker" not in repr(record)
    payload = json.loads(summary.model_dump_json()) | {"password_hash": "private hash marker"}
    assert set(UserSummary.model_validate(payload).model_dump()) == expected
