from alembic import context

from apps.evaluation.models import EvaluationDecision, EvaluationRun, FeedbackEvent  # noqa: F401
from apps.learning.models import LearningProposal  # noqa: F401
from apps.opportunities.models import Opportunity  # noqa: F401
from apps.research.models import ResearchRun  # noqa: F401
from apps.sources.models import CollectionRun, SourceRecord, SourceVersion  # noqa: F401
from config.settings import Settings
from database.base import Base
from database.session import make_engine

settings = Settings()

if context.is_offline_mode():
    context.configure(
        url=settings.database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = make_engine(settings.database_url)
    try:
        with engine.connect() as conn:
            context.configure(connection=conn, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
