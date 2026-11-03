"""Canonical ASCII account email; syntax validation must never perform DNS I/O."""

from email_validator import EmailNotValidError, validate_email


def normalize_email(value: str) -> str:
    """Apply the app's case-insensitive account identity policy, not mail delivery rules.

    Demo accounts accept ASCII dot-atom addresses with DNS-style domains. Quoted
    local parts, domain literals, display names and SMTPUTF8 are out of scope.
    Original input is neither retained nor included in validation exceptions.
    """
    if not isinstance(value, str) or len(value) > 320:
        raise ValueError("Invalid account email")
    candidate = value.strip(" \t\r\n")
    if not candidate.isascii() or not 3 <= len(candidate) <= 254:
        raise ValueError("Invalid account email")
    try:
        result = validate_email(
            candidate,
            check_deliverability=False,
            allow_smtputf8=False,
            allow_quoted_local=False,
            allow_domain_literal=False,
            allow_display_name=False,
            strict=True,
        )
    except EmailNotValidError:
        raise ValueError("Invalid account email") from None
    if result.ascii_email is None:
        raise ValueError("Invalid account email")
    return result.ascii_email.lower()
