"""Google-signed ID tokens, verified locally using Google's bounded JWKS cache.

Credentials never leave this service, enter URLs, logs, or error messages.
"""
import asyncio
import re
import time
from datetime import datetime, timezone

import httpx
from jose import JWTError, jwt
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.models.user import User
from app.services import email_login
from app.services.account_admission import lock_registration, new_verified_user
from app.services.auth_rate_limit import auth_error

JWKS_URL = 'https://www.googleapis.com/oauth2/v3/certs'
_EMAIL = TypeAdapter(EmailStr)


class GoogleTokenVerifier:
    def __init__(self, client=None):
        self.client = client
        self.keys = []
        self.expires = 0
        self.lock = asyncio.Lock()
        self.last_fetch = float('-inf')

    async def _fetch(self):
        try:
            if self.client is None:
                async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
                    response = await client.get(JWKS_URL)
            else:
                response = await self.client.get(JWKS_URL, timeout=5)
            response.raise_for_status()
            if len(response.content) > 65536:
                raise ValueError()
            keys = response.json()['keys']
            if not isinstance(keys, list) or not 1 <= len(keys) <= 20:
                raise ValueError()
            match = re.search(r'(?:^|,)\s*max-age=(\d+)', response.headers.get('Cache-Control', ''))
            ttl = min(86400, int(match[1])) if match else 300
            self.keys, self.expires = keys, time.monotonic() + ttl
            self.last_fetch = time.monotonic()
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise auth_error(503, 'GOOGLE_AUTH_UNAVAILABLE', 'Google 登录暂不可用，请使用邮箱验证码。') from None

    async def verify(self, credential):
        client_id = (settings.google_client_id or '').strip()
        if not client_id:
            raise auth_error(404, 'GOOGLE_LOGIN_DISABLED', 'Google 登录尚未配置，请使用邮箱验证码。')
        try:
            header = jwt.get_unverified_header(credential)
            kid = header.get('kid')
            if header.get('alg') != 'RS256' or not isinstance(kid, str) or not 1 <= len(kid) <= 256:
                raise ValueError()
        except (JWTError, ValueError, TypeError):
            raise auth_error(401, 'GOOGLE_TOKEN_INVALID', 'Google 登录凭证无效或已过期，请重新登录。') from None
        async with self.lock:
            if time.monotonic() >= self.expires:
                await self._fetch()
            key = next((k for k in self.keys if isinstance(k, dict) and k.get('kid') == kid), None)
            # Allow rotation without turning arbitrary kid values into a fetch storm.
            if key is None and time.monotonic() - self.last_fetch >= 5:
                await self._fetch()
                key = next((k for k in self.keys if isinstance(k, dict) and k.get('kid') == kid), None)
        try:
            if key is None or key.get('kty') != 'RSA' or key.get('use', 'sig') != 'sig' or key.get('alg', 'RS256') != 'RS256':
                raise ValueError()
            claims = jwt.decode(credential, key, algorithms=['RS256'], audience=client_id,
                                issuer=['accounts.google.com', 'https://accounts.google.com'],
                                options={'require_exp': True, 'require_iat': True, 'require_sub': True,
                                         'require_aud': True, 'require_iss': True})
            if (claims.get('aud') != client_id or claims.get('email_verified') is not True
                    or not isinstance(claims.get('sub'), str) or not 1 <= len(claims['sub']) <= 255
                    or not isinstance(claims.get('email'), str) or len(claims['email']) > 254
                    or not isinstance(claims.get('iat'), int) or isinstance(claims['iat'], bool)
                    or claims['iat'] > time.time() + 60):
                raise ValueError()
            claims['email'] = str(_EMAIL.validate_python(claims['email'])).lower()
            return claims
        except (JWTError, ValueError, TypeError, ValidationError):
            raise auth_error(401, 'GOOGLE_TOKEN_INVALID', 'Google 登录凭证无效或已过期，请重新登录。') from None


verifier = GoogleTokenVerifier()


async def resolve_google_account(db, claims):
    email, subject = claims['email'], claims['sub']
    await lock_registration(db)
    await email_login.lock_login_email(db, email)
    user = await db.scalar(select(User).where(User.google_sub == subject).with_for_update())
    if user is None:
        matches = list((await db.scalars(select(User).where(email_login.email_ownership_filter(email)).with_for_update())).all())
        if len(matches) > 1:
            raise email_login._collision()
        user = matches[0] if matches else None
        if user is not None:
            if user.google_sub is not None and user.google_sub != subject:
                raise email_login._collision()
            if user.email_login_address not in {None, email}:
                raise email_login._collision()
            # Never attach an elevated legacy account by an email match alone.
            if user.is_admin:
                raise email_login._collision()
            user.google_sub = subject
            user.email_verified_at = user.email_verified_at or datetime.now(timezone.utc)
        else:
            user = await new_verified_user(db, email, google_sub=subject)
            db.add(user)
    if not user.is_active:
        raise auth_error(403, 'ACCOUNT_DISABLED', '账户已停用，请联系管理员。')
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise email_login._collision() from None
    return user
