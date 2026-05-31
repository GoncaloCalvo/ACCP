# Re-export Base so external consumers (alembic/env.py, session.py) keep their import path.
from app.db._base import Base  # noqa: F401

# Import all ORM models so they register with Base.metadata.
# Alembic's autogenerate reads Base.metadata — every model must be imported here.
from app.db.models.project import Project, User  # noqa: F401
from app.db.models.document import Document  # noqa: F401
from app.db.models.document_version import DocumentVersion  # noqa: F401
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule  # noqa: F401
