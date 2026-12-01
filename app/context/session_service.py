import hashlib
import secrets
import uuid

from datetime import datetime, timedelta, timezone

from app.context.database import (
    get_connection,
    execute_query,
    NEON_DATABASE_URL,
)

SESSION_DURATION_DAYS = 7


def _utc_now():
    return datetime.now(timezone.utc)


def _db_timestamp(value: datetime):
    """
    Neon expects datetime objects.
    SQLite stores timestamps as ISO-formatted strings.
    """
    if NEON_DATABASE_URL:
        return value

    return value.isoformat()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_guest_session():
    session_id = str(uuid.uuid4())
    user_id = f"guest_{uuid.uuid4().hex}"
    session_token = secrets.token_urlsafe(32)

    now = _utc_now()
    expires_at = now + timedelta(days=SESSION_DURATION_DAYS)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        execute_query(
            cursor,
            """
            INSERT INTO users (user_id)
            VALUES (?)
            """,
            (user_id,),
        )

        execute_query(
            cursor,
            """
            INSERT INTO guest_sessions (
                session_id,
                user_id,
                token_hash,
                created_at,
                expires_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                user_id,
                _hash_token(session_token),
                _db_timestamp(now),
                _db_timestamp(expires_at),
            ),
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return {
        "session_id": session_id,
        "user_id": user_id,
        "session_token": session_token,
        "expires_at": expires_at.isoformat(),
    }


def get_active_guest_session(session_token: str):
    if not session_token:
        return None

    token_hash = _hash_token(session_token)
    now = _db_timestamp(_utc_now())

    connection = get_connection()

    try:
        cursor = connection.cursor()

        execute_query(
            cursor,
            """
            SELECT session_id, user_id, expires_at
            FROM guest_sessions
            WHERE token_hash = ?
              AND revoked_at IS NULL
              AND expires_at > ?
            """,
            (token_hash, now),
        )

        session = cursor.fetchone()

        if session is None:
            return None

        return {
            "session_id": session[0],
            "user_id": session[1],
            "expires_at": session[2],
        }

    finally:
        connection.close()


def revoke_guest_session(session_token: str):
    if not session_token:
        return False

    token_hash = _hash_token(session_token)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        execute_query(
            cursor,
            """
            UPDATE guest_sessions
            SET revoked_at = ?
            WHERE token_hash = ?
              AND revoked_at IS NULL
            """,
            (
                _db_timestamp(_utc_now()),
                token_hash,
            ),
        )

        revoked = cursor.rowcount > 0

        connection.commit()

        return revoked

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()