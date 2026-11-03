"""Explicit model registration for migration metadata, without application startup."""

from app.db.metadata import metadata
from app.modules.auth.models import User
from app.modules.branches.models import Branch
from app.modules.organizations.models import Organization

__all__ = ["Branch", "Organization", "User", "metadata"]
