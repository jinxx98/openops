"""Single-admin authentication with server-side sessions."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from openops.core.config import Settings
from openops.core.passwords import hash_password, verify_password
from openops.models import Session
from openops.repositories.sessions import SessionRepository

TOUCH_EVERY = timedelta(minutes=1)
# Verified when the username is wrong, so both failures take the same time.
_DUMMY_HASH = hash_password("timing-equaliser")


class LoginDisabledError(Exception):
    pass


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_credentials(settings: Settings, username: str, password: str) -> bool:
    if not settings.admin_user or not settings.admin_password_hash:
        raise LoginDisabledError
    user_ok = hmac.compare_digest(username.encode(), settings.admin_user.encode())
    password_ok = verify_password(
        settings.admin_password_hash if user_ok else _DUMMY_HASH, password
    )
    return user_ok and password_ok


async def create_session(db: AsyncSession, settings: Settings, now: datetime) -> str:
    """Store a new session and return the cookie token (never stored itself)."""
    token = secrets.token_urlsafe(32)
    repo = SessionRepository(db)
    await repo.delete_expired(now)
    repo.add(
        Session(
            id_hash=token_hash(token),
            last_used_at=now,
            expires_at=now + timedelta(hours=settings.session_ttl_h),
        )
    )
    await db.commit()
    return token


async def resolve_session(
    db: AsyncSession, settings: Settings, token: str, now: datetime
) -> Session | None:
    """Return the live session for a token, enforcing both the absolute and idle limits."""
    repo = SessionRepository(db)
    row = await repo.get(token_hash(token))
    if row is None:
        return None
    idle_limit = row.last_used_at + timedelta(hours=settings.session_idle_h)
    if now >= row.expires_at or now >= idle_limit:
        await repo.delete(row.id_hash)
        await db.commit()
        return None
    if now - row.last_used_at >= TOUCH_EVERY:
        row.last_used_at = now  # expires_at is deliberately left unchanged
    await db.commit()
    return row


async def end_session(db: AsyncSession, token: str | None) -> None:
    if token:
        await SessionRepository(db).delete(token_hash(token))
    await db.commit()
