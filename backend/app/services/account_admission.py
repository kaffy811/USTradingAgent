"""One transactional registration cap for verified Google and email identities."""
import asyncio
import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User
from app.services.auth_rate_limit import auth_error


async def lock_registration(db):
    # All registering channels take this lock FIRST, then the email ownership
    # lock, and retain both through count, insert and commit. READ COMMITTED
    # sees the preceding registrant's commit after waiting for this lock.
    key = int.from_bytes(hashlib.sha256(b'ta:registration-cap:v1').digest()[:8], 'big', signed=True)
    await db.execute(select(func.pg_advisory_xact_lock(key)))


async def new_verified_user(db, email, *, google_sub=None):
    allowed = {v.strip().lower() for v in settings.extra_allowed_emails.split(',') if v.strip()}
    count = await db.scalar(select(func.count()).select_from(User))
    if count >= settings.max_registered_users and email not in allowed:
        raise auth_error(403, 'INVITE_LIMIT_REACHED',
                         f'内测名额已满（上限 {settings.max_registered_users} 人），如需开通请联系管理员')
    password = await asyncio.to_thread(hash_password, secrets.token_urlsafe(32))
    return User(id=uuid.uuid4(), username=('google_' if google_sub else 'email_') + secrets.token_hex(12),
                email=email, email_login_address=email, google_sub=google_sub,
                hashed_password=password, is_active=True, is_admin=False,
                email_verified_at=datetime.now(timezone.utc))
