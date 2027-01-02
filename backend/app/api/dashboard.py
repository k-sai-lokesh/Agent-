"""The signed-in user's overview."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas.dashboard import Dashboard
from app.security.dependencies import CurrentUser, Db
from app.services import dashboard

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=Dashboard)
def overview(
    user: CurrentUser,
    db: Db,
    # Minutes ahead of UTC, so that "today" means the viewer's today.
    utc_offset: Annotated[int, Query(ge=-840, le=840)] = 0,
) -> Dashboard:
    return dashboard.build(db, user.id, utc_offset)
