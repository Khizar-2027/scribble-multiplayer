from collections.abc import AsyncGenerator

import uuid

from fastapi import (
    Depends,
    HTTPException,
    status,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal
from app.models.room_membership import RoomMembership
from app.repositories.membership_repository import (
    get_membership_by_room_code_and_token_hash,
)
from app.services.room_service import hash_session_token


bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_authenticated_membership(
    code: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    session: AsyncSession = Depends(get_db),
) -> uuid.UUID:

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_session_token(credentials.credentials)

    membership = await get_membership_by_room_code_and_token_hash(
        session=session,
        room_code=code,
        token_hash=token_hash,
    )

    if membership is None or membership.status == "left":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    membership_id = membership.id

    # End the authentication read transaction.
    await session.rollback()

    return membership_id