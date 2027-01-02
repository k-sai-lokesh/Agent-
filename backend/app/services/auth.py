"""Accounts and sessions."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditLog, Dataset, User, UserSession
from app.storage import files
from app.security.passwords import (
    DUMMY_HASH,
    hash_password,
    hash_token,
    new_session_token,
    verify_password,
)


logger = logging.getLogger("agentiq.auth")


class EmailTaken(Exception):
    pass


def audit(db: Session, action: str, ip: str | None, user_id: uuid.UUID | None = None) -> None:
    db.add(AuditLog(action=action, ip_address=ip, user_id=user_id))


def register(db: Session, email: str, password: str, full_name: str) -> User:
    user = User(email=email, full_name=full_name, password_hash=hash_password(password))
    db.add(user)
    try:
        # The unique constraint decides, so two simultaneous requests cannot both win.
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise EmailTaken from error
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(user.password_hash if user else DUMMY_HASH, password)
    return user if user and valid else None


def start_session(db: Session, user: User, hours: int) -> str:
    """Create a session and return the token. Only its hash is saved."""
    now = datetime.now(timezone.utc)
    db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at <= now)
    )
    token = new_session_token()
    db.add(
        UserSession(
            user_id=user.id, token_hash=hash_token(token), expires_at=now + timedelta(hours=hours)
        )
    )
    return token


def list_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    query = (
        select(UserSession)
        .where(
            UserSession.user_id == user_id, UserSession.expires_at > datetime.now(timezone.utc)
        )
        .order_by(UserSession.created_at.desc())
    )
    return list(db.scalars(query))


def find_session(db: Session, user_id: uuid.UUID, session_id: uuid.UUID) -> UserSession | None:
    # Filtering by owner in the query is the pattern for every user-owned record.
    return db.scalar(
        select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id)
    )


def change_password(db: Session, user: User, new_password: str, keep: UserSession) -> None:
    """Save the new password and sign out every other device. The caller commits."""
    user.password_hash = hash_password(new_password)
    db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != keep.id)
    )


def delete_account(db: Session, user: User) -> None:
    """Remove the user and everything they own. Commits."""
    paths = [
        files.stored_path(user.id, dataset_id, file_type)
        for dataset_id, file_type in db.execute(
            select(Dataset.id, Dataset.file_type).where(Dataset.user_id == user.id)
        )
    ]
    # The database removes sessions, datasets, documents, questions and models with the user.
    db.delete(user)
    db.commit()
    # After the commit, so a failed delete never leaves a record without its file.
    try:
        for path in paths:
            path.unlink(missing_ok=True)
        if paths and not any(paths[0].parent.iterdir()):
            paths[0].parent.rmdir()
    except OSError:
        logger.exception("Could not remove all files of a deleted account")
