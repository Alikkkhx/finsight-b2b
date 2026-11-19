"""Offline protocol properties; live authentication is tested against real PostgreSQL."""

import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.modules.auth.http.protocol import (
    AuthProtocolError,
    CsrfBinding,
    CsrfCodec,
    canonical_origin,
    client_address,
)
from app.modules.auth.sessions.tokens import FAMILY_SECONDS, TokenCodec
from pydantic import SecretBytes


@pytest.fixture
def csrf():
    return CsrfCodec(TokenCodec(SecretBytes(bytes(range(32)))))


def test_signed_csrf_is_random_and_bound_to_exact_session(csrf):
    binding = CsrfBinding(uuid4(), uuid4(), int(time.time()) + 3600)
    value = csrf.issue(binding)
    assert value != csrf.issue(binding)
    assert csrf.validate(value, value, binding=binding) == value
    other = CsrfBinding(binding.organization_id, uuid4(), binding.expires_at)
    for supplied in (None, other):
        with pytest.raises(AuthProtocolError):
            csrf.validate(value, value, binding=supplied)


def test_preauth_csrf_cannot_authorize_refresh_and_header_is_required(csrf):
    value = csrf.issue()
    assert csrf.validate(value, value) == value
    with pytest.raises(AuthProtocolError):
        csrf.validate(value, value, binding=CsrfBinding(uuid4(), uuid4(), int(time.time()) + 100))
    for header in (None, "", value + "x"):
        with pytest.raises(AuthProtocolError):
            csrf.validate(value, header)


def test_signature_tampering_and_other_key_are_rejected(csrf):
    value = csrf.issue()
    bad = value[:-1] + ("a" if value[-1] != "a" else "b")
    with pytest.raises(AuthProtocolError):
        csrf.validate(bad, bad)
    other = CsrfCodec(TokenCodec(SecretBytes(bytes(reversed(range(32))))))
    with pytest.raises(AuthProtocolError):
        other.validate(value, value)


@pytest.mark.parametrize("backstep", [1, 60])
def test_csrf_renewal_after_clock_backstep_only_shortens_deadline(csrf, monkeypatch, backstep):
    issued_at = 1_900_000_000
    monkeypatch.setattr(
        "app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: issued_at)
    )
    binding = CsrfBinding(uuid4(), uuid4(), issued_at + FAMILY_SECONDS)
    previous = csrf.issue(binding)
    now = issued_at - backstep
    monkeypatch.setattr("app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: now))

    # Keep strict validation: the old token lies outside the current lifetime bound.
    with pytest.raises(AuthProtocolError):
        csrf.validate(previous, previous, binding=binding)
    renewed = csrf.issue(binding)
    assert int(renewed.split(".")[-2]) == now + FAMILY_SECONDS < binding.expires_at
    assert csrf.validate(renewed, renewed, binding=binding) == renewed
    with pytest.raises(AuthProtocolError):
        csrf.validate(renewed, previous, binding=binding)


@pytest.mark.parametrize("remaining", [0, -1])
def test_csrf_renewal_cannot_extend_an_expired_session(csrf, monkeypatch, remaining):
    now = 1_900_000_000
    monkeypatch.setattr("app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: now))
    binding = CsrfBinding(uuid4(), uuid4(), now + remaining)
    with pytest.raises(AuthProtocolError):
        csrf.issue(binding)


def test_csrf_renewal_never_exceeds_the_absolute_session_deadline(csrf, monkeypatch):
    now = 1_900_000_000
    monkeypatch.setattr("app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: now))
    binding = CsrfBinding(uuid4(), uuid4(), now + 1)
    token = csrf.issue(binding)
    assert int(token.split(".")[-2]) == binding.expires_at
    monkeypatch.setattr(
        "app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: now + 1)
    )
    with pytest.raises(AuthProtocolError):
        csrf.validate(token, token, binding=binding)


@pytest.mark.parametrize(
    "value",
    [
        "http://bank.example",
        "https://bank.example/",
        "https://user:pass@bank.example",
        "https://bank.example?q=x",
        "null",
        "https://BANK.example",
        "https://bank.example#x",
    ],
)
def test_origin_rejects_ambiguous_or_insecure_values(value):
    with pytest.raises(AuthProtocolError):
        canonical_origin(value)


def test_insecure_cookie_exception_is_explicit_and_local():
    assert canonical_origin("https://bank.example") == "https://bank.example"
    assert canonical_origin("http://127.0.0.1:3000", insecure=True) == "http://127.0.0.1:3000"
    with pytest.raises(AuthProtocolError):
        canonical_origin("https://bank.example", insecure=True)


def test_peer_address_normalization_never_uses_forwarded_header_lists():
    assert client_address("198.51.100.1") == "198.51.100.1"
    assert client_address("2001:db8:1::123") == "2001:db8:1::/64"
    for value in ("198.51.100.1, 127.0.0.1", "localhost", "fe80::1%eth0", None):
        with pytest.raises(AuthProtocolError):
            client_address(value)
