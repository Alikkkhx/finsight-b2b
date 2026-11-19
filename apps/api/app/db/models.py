"""Explicit model registration for migration metadata, without application startup."""

from app.db.metadata import metadata
from app.modules.audit.models import AuditLog
from app.modules.auth.access.models import (
    Role,
    UserBranchGrant,
    UserPermission,
    UserRole,
    UserScope,
)
from app.modules.auth.http.models import AuthRateBucket, AuthRoute
from app.modules.auth.models import User
from app.modules.auth.sessions.models import AuthSession, RefreshToken
from app.modules.branches.models import Branch
from app.modules.datasets.import_models import ImportRun, StagedDisbursement
from app.modules.datasets.mapping_models import DatasetMapping
from app.modules.datasets.models import Dataset, DatasetVersion
from app.modules.datasets.publication_models import BranchReleaseHead, ReleasePublication
from app.modules.datasets.quality_models import QualityReport
from app.modules.datasets.release_models import DataRelease
from app.modules.datasets.release_validation_models import CoverageControl, ReleaseValidation
from app.modules.datasets.upload_models import DatasetUpload
from app.modules.jobs.models import Job, JobAttempt, JobRoute, OutboxEvent
from app.modules.organizations.models import Organization

__all__ = [
    "AuthRoute",
    "AuthRateBucket",
    "AuthSession",
    "AuditLog",
    "Branch",
    "BranchReleaseHead",
    "ReleasePublication",
    "CoverageControl",
    "DataRelease",
    "ReleaseValidation",
    "Dataset",
    "DatasetMapping",
    "DatasetUpload",
    "DatasetVersion",
    "ImportRun",
    "Job",
    "JobAttempt",
    "JobRoute",
    "Organization",
    "OutboxEvent",
    "QualityReport",
    "Role",
    "RefreshToken",
    "StagedDisbursement",
    "User",
    "UserBranchGrant",
    "UserPermission",
    "UserRole",
    "UserScope",
    "metadata",
]
