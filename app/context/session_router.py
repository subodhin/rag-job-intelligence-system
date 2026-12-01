from fastapi import APIRouter, Header, HTTPException

from app.context.session_service import (
    create_guest_session,
    get_active_guest_session,
    revoke_guest_session,
)

router = APIRouter(
    prefix="/sessions",
    tags=["Guest Sessions"],
)


def get_session_from_header(
    authorization: str | None = Header(default=None),
):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Session token required",
        )

    scheme, separator, token = authorization.partition(" ")

    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header",
        )

    session = get_active_guest_session(token.strip())

    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
        )

    return session


@router.post("/guest")
def create_guest():
    """
    Create a guest session.

    The token is returned to the trusted Next.js server,
    not directly exposed to browser JavaScript.
    """
    return create_guest_session()


@router.get("/current")
def get_current_session(
    authorization: str | None = Header(default=None),
):
    session = get_session_from_header(authorization)

    return {
        "session_id": session["session_id"],
        "user_id": session["user_id"],
        "expires_at": session["expires_at"],
    }


@router.delete("/current")
def delete_current_session(
    authorization: str | None = Header(default=None),
):
    session = get_session_from_header(authorization)

    revoked = revoke_guest_session(
        authorization.partition(" ")[2].strip()
    )

    if not revoked:
        raise HTTPException(
            status_code=401,
            detail="Session could not be revoked",
        )

    return {
        "message": "Session revoked successfully",
        "session_id": session["session_id"],
    }