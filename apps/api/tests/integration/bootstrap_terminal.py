"""Linux PTY and real PostgreSQL. No password mocking or persistent demo account."""

import errno
import json
import os
import pty
import select
import subprocess
import sys
import termios
from contextlib import contextmanager
from time import monotonic
from uuid import UUID, uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.bootstrap.schemas import BootstrapResult
from app.modules.auth.passwords import verify_password
from sqlalchemy import text


def options(slug):
    return [
        sys.executable,
        "-m",
        "app.bootstrap",
        "--organization-slug",
        slug,
        "--organization-name",
        "Synthetic PTY bank",
        "--admin-email",
        "pty@example.com",
    ]


@contextmanager
def terminal(slug):
    master, slave = pty.openpty()
    process = subprocess.Popen(
        options(slug), stdin=slave, stdout=slave, stderr=slave, start_new_session=True
    )
    os.close(slave)
    output = bytearray()

    def read_until(marker=None):
        deadline = monotonic() + 25
        while monotonic() < deadline:
            if marker is not None and marker in output:
                return
            if select.select([master], [], [], 0.05)[0]:
                try:
                    chunk = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    chunk = b""
                if chunk:
                    output.extend(chunk)
                elif process.poll() is not None:
                    break
            elif process.poll() is not None:
                break
        if marker is not None:
            assert marker in output, "Hidden terminal prompt was not reached"
        else:
            process.wait(timeout=2)

    def enter(marker, value):
        read_until(marker)
        assert not termios.tcgetattr(master)[3] & termios.ECHO, "Password echo is enabled"
        os.write(master, value)

    try:
        yield process, output, enter, read_until
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        os.close(master)


def test_actual_terminal_creates_once_without_password_echo(engines, bootstrapped):
    slug = "pty-" + uuid4().hex
    password = " Синтетический PTY пароль №123 "
    with terminal(slug) as (process, output, enter, finish):
        enter(b"Admin password: ", password.encode() + b"\n")
        enter(b"Confirm admin password: ", password.encode() + b"\n")
        finish()
        assert process.returncode == 0
        raw = bytes(output)
        assert password.encode() not in raw and b"$argon2" not in raw
        response = json.loads(raw[raw.index(b'{"status":') :].strip())
        assert response.pop("status") == "created"
        assert set(response) == {"organization_id", "admin_user_id", "request_id", "audit_id"}
        result = BootstrapResult(**{key: UUID(value) for key, value in response.items()})
        bootstrapped.append(result)
    with tenant_transaction(engines["migrator"], result.organization_id) as c:
        encoded = c.scalar(
            text("SELECT password_hash FROM app.users WHERE id=:id"), {"id": result.admin_user_id}
        )
        assert verify_password(password, encoded)
        assert c.scalar(text("SELECT count(*) FROM app.audit_logs")) == 1
    different = b"Different synthetic PTY password"
    with terminal(slug) as (process, output, enter, finish):
        enter(b"Admin password: ", different + b"\n")
        enter(b"Confirm admin password: ", different + b"\n")
        finish()
        assert process.returncode == 3
        assert b"already exists" in output and different not in output and b"created" not in output
    with tenant_transaction(engines["migrator"], result.organization_id) as c:
        assert (
            c.scalar(
                text("SELECT password_hash FROM app.users WHERE id=:id"),
                {"id": result.admin_user_id},
            )
            == encoded
        )
        assert c.scalar(text("SELECT count(*) FROM app.audit_logs")) == 1


@pytest.mark.parametrize("cancel", [False, True])
def test_actual_terminal_mismatch_or_eof_never_reports_success(cancel):
    marker = b"Synthetic terminal private marker"
    with terminal("pty-" + uuid4().hex) as (process, output, enter, finish):
        enter(b"Admin password: ", b"\x04" if cancel else marker + b"\n")
        if not cancel:
            enter(b"Confirm admin password: ", marker + b"different\n")
        finish()
        assert process.returncode == (130 if cancel else 2)
        assert marker not in output and b"created" not in output and b"Traceback" not in output


def test_pipe_input_is_rejected_before_prompt_or_database():
    marker = "Synthetic piped password marker"
    result = subprocess.run(
        options("pty-" + uuid4().hex),
        input=marker + "\n" + marker,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2
    assert marker not in result.stdout + result.stderr
    assert "Admin password:" not in result.stderr and "created" not in result.stdout
