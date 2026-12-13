from collections.abc import AsyncIterator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings

settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


@event.listens_for(Session, "after_begin")
def set_transaction_context(session: Session, _transaction, connection) -> None:
    """Apply trusted request context to every transaction on this session."""
    user_id = session.info.get("user_id")
    organisation_id = session.info.get("organisation_id")
    if user_id:
        connection.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)})
    if organisation_id:
        connection.execute(
            text("SELECT set_config('app.organisation_id', :organisation_id, true)"),
            {"organisation_id": str(organisation_id)},
        )


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session
