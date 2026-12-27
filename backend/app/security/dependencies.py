"""`CurrentUser`: add it to any endpoint to require a signed-in user."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import User, UserSession
from app.security.passwords import hash_token

SESSION_COOKIE = "agentiq_session"

Db = Annotated[Session, Depends(get_db)]


def get_current_session(request: Request, db: Db) -> tuple[User, UserSession]:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        row = db.execute(
            select(User, UserSession)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == hash_token(token),
                UserSession.expires_at > datetime.now(timezone.utc),
            )
        ).first()
        if row:
            return row[0], row[1]
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")


CurrentSession = Annotated[tuple[User, UserSession], Depends(get_current_session)]


def get_current_user(current: CurrentSession) -> User:
    return current[0]


CurrentUser = Annotated[User, Depends(get_current_user)]
