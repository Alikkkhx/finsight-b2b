"""Independent cryptographic and strict input expectations; no database mocks."""

import runpy
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from app.modules.auth.sessions.config import load_codec
from app.modules.auth.sessions.errors import SessionDenied
from app.modules.auth.sessions.schemas import SessionSubject
from app.modules.auth.sessions.tokens import TokenCodec, new_refresh, parse_refresh, refresh_digest
from pydantic import SecretBytes, SecretStr, ValidationError


@pytest.fixture
def codec():
    return TokenCodec(SecretBytes(bytes(range(32))))


def test_real_jwt_and_refresh_are_bounded_private_and_independent(codec):
    org, user, session = uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    encoded = codec.issue_access(org, user, session, 3, now, now + timedelta(days=7))
    claims = codec.decode_access(encoded)
    assert (claims.organization_id, claims.user_id, claims.session_id, claims.version) == (
        org,
        user,
        session,
        3,
    )
    assert claims.expires_at - claims.issued_at == 600
    assert encoded.get_secret_value() not in repr(encoded) + repr(codec)
    refresh = new_refresh(org, session)
    other = new_refresh(org, session)
    parsed = parse_refresh(refresh)
    assert (parsed.organization_id, parsed.session_id) == (org, session)
    assert refresh != other and len(refresh_digest(refresh)) == 64
    assert refresh_digest(refresh) != refresh_digest(other)
    assert refresh.get_secret_value() not in repr(parsed)


def test_jwt_cannot_outlive_family(codec):
    now = datetime.now(UTC)
    value = codec.issue_access(uuid4(), uuid4(), uuid4(), 1, now, now + timedelta(seconds=23))
    assert codec.decode_access(value).expires_at - int(now.timestamp()) == 23


@pytest.mark.parametrize(
    "change",
    [
        {"iss": "foreign"},
        {"aud": "foreign"},
        {"ver": True},
        {"ver": 0},
        {"exp": "string"},
        {"exp": True},
        {"iat": True},
        {"sub": "invalid"},
        {"org": "invalid"},
        {"sid": "invalid"},
        {"jti": "invalid"},
        {"roles": ["organization_admin"]},
        {"email": "secret@example.com"},
        {"nbf": 9999999999},
        {"exp": 1},
        {"iat": 9999999999},
    ],
)
def test_real_signed_but_invalid_claims_are_denied(codec, change):
    now = int(datetime.now(UTC).timestamp())
    payload = dict(
        iss="finsight-ai",
        aud="finsight-api",
        sub=str(uuid4()),
        org=str(uuid4()),
        sid=str(uuid4()),
        ver=1,
        jti=str(uuid4()),
        iat=now,
        nbf=now,
        exp=now + 600,
    )
    payload.update(change)
    raw = jwt.encode(
        payload, codec.key.get_secret_value(), algorithm="HS256", headers={"typ": "at+jwt"}
    )
    with pytest.raises(SessionDenied, match="^Session denied$"):
        codec.decode_access(SecretStr(raw))


@pytest.mark.parametrize(
    "field", ["iss", "aud", "sub", "org", "sid", "ver", "jti", "iat", "nbf", "exp"]
)
def test_required_claims_are_required_even_with_valid_signature(codec, field):
    now = int(datetime.now(UTC).timestamp())
    payload = dict(
        iss="finsight-ai",
        aud="finsight-api",
        sub=str(uuid4()),
        org=str(uuid4()),
        sid=str(uuid4()),
        ver=1,
        jti=str(uuid4()),
        iat=now,
        nbf=now,
        exp=now + 600,
    )
    payload.pop(field)
    raw = jwt.encode(
        payload, codec.key.get_secret_value(), algorithm="HS256", headers={"typ": "at+jwt"}
    )
    with pytest.raises(SessionDenied):
        codec.decode_access(SecretStr(raw))


@pytest.mark.parametrize(
    "algorithm,headers",
    [
        ("HS384", {"typ": "at+jwt"}),
        ("HS256", {"typ": "JWT"}),
        ("HS256", {"typ": "at+jwt", "jku": "https://untrusted.invalid/key"}),
        ("HS256", {"typ": "at+jwt", "kid": "untrusted"}),
    ],
)
def test_algorithm_and_header_policy_are_fixed(codec, algorithm, headers):
    now = int(datetime.now(UTC).timestamp())
    payload = dict(
        iss="finsight-ai",
        aud="finsight-api",
        sub=str(uuid4()),
        org=str(uuid4()),
        sid=str(uuid4()),
        ver=1,
        jti=str(uuid4()),
        iat=now,
        nbf=now,
        exp=now + 600,
    )
    good = jwt.encode(
        payload, codec.key.get_secret_value(), algorithm="HS256", headers={"typ": "at+jwt"}
    )
    assert codec.decode_access(SecretStr(good)).version == 1
    # Only invalid-algorithm fixture generation may emit the expected key-length warning.
    # The actual decode below retains the suite's warnings-as-errors policy.
    with warnings.catch_warnings(record=True) as generated_warnings:
        warnings.simplefilter("always")
        raw = jwt.encode(
            payload, codec.key.get_secret_value(), algorithm=algorithm, headers=headers
        )
    assert all(w.category.__name__ == "InsecureKeyLengthWarning" for w in generated_warnings)
    with pytest.raises(SessionDenied):
        codec.decode_access(SecretStr(raw))


@pytest.mark.parametrize("raw", ["", "a" * 4097, "a.b.c", "Bearer secret", "a.b.c.d"])
def test_malformed_access_never_echoes_input(codec, raw):
    with pytest.raises(SessionDenied) as error:
        codec.decode_access(SecretStr(raw))
    assert str(error.value) == "Session denied"


def test_tampered_signature_wrong_key_and_plain_string_are_denied(codec):
    now = datetime.now(UTC)
    token = codec.issue_access(uuid4(), uuid4(), uuid4(), 1, now, now + timedelta(days=7))
    raw = token.get_secret_value()
    parts = raw.split(".")
    parts[2] = ("a" if parts[2][0] != "a" else "b") + parts[2][1:]
    for bad in (SecretStr(".".join(parts)), raw):
        with pytest.raises(SessionDenied):
            codec.decode_access(bad)
    with pytest.raises(SessionDenied):
        TokenCodec(SecretBytes(bytes(reversed(range(32))))).decode_access(token)


@pytest.mark.parametrize("value", [b"", b"short", b"x" * 31, b"x" * 33, "x" * 32])
def test_no_default_or_wrong_sized_key(value):
    with pytest.raises(ValueError, match="^Invalid session signing key$"):
        TokenCodec(SecretBytes(value) if isinstance(value, bytes) else value)


@pytest.mark.parametrize("change", ["secret", "uppercase", "padding", "extra", "wrong-version"])
def test_refresh_routing_requires_canonical_format(change):
    raw = new_refresh(uuid4(), uuid4()).get_secret_value()
    parts = raw.split(".")
    if change == "secret":
        parts[-1] = "x"
    elif change == "uppercase":
        parts[1] = parts[1].upper()
    elif change == "padding":
        parts[-1] += "="
    elif change == "extra":
        parts.append("unexpected")
    else:
        parts[0] = "fsr0"
    with pytest.raises(SessionDenied):
        parse_refresh(SecretStr(".".join(parts)))


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_authorization_version": True},
        {"expected_authorization_version": 0},
        {"organization_id": str(uuid4())},
        {"roles": ("organization_admin",)},
        {"session_id": uuid4()},
        {"access_token": "synthetic-private-token"},
    ],
)
def test_session_subject_rejects_client_privilege_fields_and_wrong_types(changes):
    values = dict(
        organization_id=uuid4(),
        user_id=uuid4(),
        expected_authorization_version=1,
        request_id=uuid4(),
    )
    with pytest.raises(ValidationError) as error:
        SessionSubject(**(values | changes))
    assert "synthetic-private-token" not in str(error.value)


def test_local_key_is_random_preserved_private_and_loadable(tmp_path, monkeypatch, capsys):
    initialize = runpy.run_path(
        str(Path(__file__).resolve().parents[3] / "scripts/init_local_auth.py")
    )["initialize"]
    directory = tmp_path / "auth"
    initialize(directory)
    path = directory / "access-key"
    before = path.read_bytes()
    initialize(directory)
    assert path.read_bytes() == before
    monkeypatch.setenv("FINSIGHT_SESSION_KEY_FILE", str(path))
    assert len(load_codec().key.get_secret_value()) == 32
    another = tmp_path / "other-auth"
    initialize(another)
    assert (another / "access-key").read_bytes() != before
    output = capsys.readouterr()
    assert before.decode().strip() not in output.out + output.err


@pytest.mark.parametrize(
    "invalid", ["", "x" * 64, "0" * 63, "0" * 65, "A" * 64, "0" * 64 + " " * 1000]
)
def test_key_file_is_not_silently_replaced_or_used_as_a_fallback(tmp_path, invalid):
    initialize = runpy.run_path(
        str(Path(__file__).resolve().parents[3] / "scripts/init_local_auth.py")
    )["initialize"]
    directory = tmp_path / "auth"
    directory.mkdir(mode=0o700)
    path = directory / "access-key"
    path.write_text(invalid, encoding="ascii")
    with pytest.raises(ValueError):
        initialize(directory)
    assert path.read_text(encoding="ascii") == invalid
    with pytest.raises(ValueError, match="^Session signing key file is missing or invalid$"):
        load_codec(path)


def test_missing_key_never_uses_environment_plaintext_or_a_default(tmp_path, monkeypatch):
    monkeypatch.setenv("FINSIGHT_SESSION_KEY_FILE", str(tmp_path / "missing"))
    monkeypatch.setenv("FINSIGHT_SESSION_KEY", "synthetic-private-key-marker")
    with pytest.raises(ValueError, match="^Session signing key file is missing or invalid$"):
        load_codec()
