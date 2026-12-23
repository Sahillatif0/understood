from alembic import context

from app.architecture.models import Base
from app.assessments import models as assessment_models  # noqa: F401
from app.core.config import get_settings
from app.core.database import get_engine
from app.experience import models as experience_models  # noqa: F401
from app.intelligence import models as intelligence_models  # noqa: F401
from app.learning import models as learning_models  # noqa: F401
from app.mastery import models as mastery_models  # noqa: F401
from app.repositories import models as repository_models  # noqa: F401
from app.retrieval import models as retrieval_models  # noqa: F401

if context.is_offline_mode():
    context.configure(
        url=get_settings().database_url.get_secret_value(),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
