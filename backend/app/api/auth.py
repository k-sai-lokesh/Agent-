"""Registration, login, sessions, and changes to one's own account."""

import uuid

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.core.config import get_settings
from app.schemas.auth import (
    Credentials,
    PasswordChange,
    PasswordConfirmation,
    ProfileUpdate,
    RegisterRequest,
    SessionResponse,
    UserResponse,
)
from app.security.dependencies import SESSION_COOKIE, CurrentSession, CurrentUser, Db
from app.security.passwords import verify_password
from app.security.rate_limit import RateLimiter, ip_limiter, login_limiter, register_limiter
from app.services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce(limiter: RateLimiter, key: str) -> None:
    if not limiter.allow(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Please try again later."
        )


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,  # JavaScript cannot read it
        secure=settings.cookie_secure,  # must be true on HTTPS
        samesite="lax",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest, request: Request, response: Response, db: Db
) -> UserResponse:
    ip = client_ip(request)
    enforce(register_limiter, ip)
    try:
        user = auth.register(db, body.email, body.password, body.full_name)
    except auth.EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "This email is already registered")
    token = auth.start_session(db, user, get_settings().session_hours)
    auth.audit(db, "register", ip, user.id)
    db.commit()
    set_session_cookie(response, token)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=UserResponse)
def login(body: Credentials, request: Request, response: Response, db: Db) -> UserResponse:
    ip = client_ip(request)
    enforce(ip_limiter, ip)
    enforce(login_limiter, f"{ip}:{body.email}")
    user = auth.authenticate(db, body.email, body.password)
    if not user:
        auth.audit(db, "login_failed", ip)
        db.commit()
        # Same message for a wrong password and an unknown email.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    token = auth.start_session(db, user, get_settings().session_hours)
    auth.audit(db, "login", ip, user.id)
    db.commit()
    # A correct password clears the count, so normal sign-ins are never locked out.
    login_limiter.forget(f"{ip}:{body.email}")
    set_session_cookie(response, token)
    return UserResponse.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(current: CurrentSession, request: Request, response: Response, db: Db) -> None:
    user, session = current
    db.delete(session)
    auth.audit(db, "logout", client_ip(request), user.id)
    db.commit()
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


def confirm_password(db: Db, user_id: uuid.UUID, password_hash: str, password: str, ip: str) -> None:
    """A signed-in browser is not enough to change who can get in."""
    key = f"confirm:{user_id}"
    enforce(login_limiter, key)
    if not verify_password(password_hash, password):
        auth.audit(db, "password_check_failed", ip, user_id)
        db.commit()
        # 403, not 401: they are still signed in.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your current password is wrong")
    login_limiter.forget(key)


@router.patch("/me", response_model=UserResponse)
def update_profile(
    body: ProfileUpdate, user: CurrentUser, request: Request, db: Db
) -> UserResponse:
    user.full_name = body.full_name
    auth.audit(db, "profile_updated", client_ip(request), user.id)
    db.commit()
    return UserResponse.model_validate(user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChange, current: CurrentSession, request: Request, db: Db
) -> None:
    user, session = current
    ip = client_ip(request)
    confirm_password(db, user.id, user.password_hash, body.current_password, ip)
    auth.change_password(db, user, body.new_password, keep=session)
    auth.audit(db, "password_changed", ip, user.id)
    db.commit()


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    body: PasswordConfirmation,
    user: CurrentUser,
    request: Request,
    response: Response,
    db: Db,
) -> None:
    ip = client_ip(request)
    confirm_password(db, user.id, user.password_hash, body.password, ip)
    auth.audit(db, "account_deleted", ip)
    auth.delete_account(db, user)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/sessions", response_model=list[SessionResponse])
def sessions(current: CurrentSession, db: Db) -> list[SessionResponse]:
    user, this_session = current
    return [
        SessionResponse(
            id=s.id,
            created_at=s.created_at,
            expires_at=s.expires_at,
            current=s.id == this_session.id,
        )
        for s in auth.list_sessions(db, user.id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(session_id: uuid.UUID, user: CurrentUser, request: Request, db: Db) -> None:
    session = auth.find_session(db, user.id, session_id)
    if not session:
        # 404, not 403: do not reveal that another user's record exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    db.delete(session)
    auth.audit(db, "session_revoked", client_ip(request), user.id)
    db.commit()
