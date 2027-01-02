"""Database tables. Import every model here so Alembic can see it."""

from app.models.analysis import AgentExecution, AnalysisRequest
from app.models.audit_log import AuditLog
from app.models.base import Base
from app.models.dataset import Dataset, DatasetColumn, DatasetQualityReport, DatasetSheet
from app.models.document import Document, DocumentChunk
from app.models.ml import MlModel, ModelEvaluation
from app.models.report import Report
from app.models.user import User, UserSession

__all__ = [
    "AgentExecution",
    "AnalysisRequest",
    "AuditLog",
    "Base",
    "Dataset",
    "DatasetColumn",
    "DatasetQualityReport",
    "DatasetSheet",
    "Document",
    "DocumentChunk",
    "MlModel",
    "ModelEvaluation",
    "Report",
    "User",
    "UserSession",
]
