from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.context.session_service import (
    create_guest_session,
    get_active_guest_session,
    revoke_guest_session,
)

bearer_scheme = HTTPBearer(auto_error=False)

router = APIRouter(
    prefix="/sessions",
    tags=["Guest Sessions"],
)


def get_session_from_header(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Session token required",
        )

    token = credentials.credentials

    session = get_active_guest_session(token)

    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
        )

    return session


@router.post("/guest")
def create_guest():
    """Create a guest session."""
    return create_guest_session()


@router.get("/current")
def get_current_session(
    session: dict = Depends(get_session_from_header),
):
    return {
        "session_id": session["session_id"],
        "user_id": session["user_id"],
        "expires_at": session["expires_at"],
    }


@router.delete("/current")
def delete_current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: dict = Depends(get_session_from_header),
):
    revoked = revoke_guest_session(credentials.credentials)

    if not revoked:
        raise HTTPException(
            status_code=401,
            detail="Session could not be revoked",
        )

    return {
        "message": "Session revoked successfully",
        "session_id": session["session_id"],
    }