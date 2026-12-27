"""Signed offline Google tokens and shared registration admission, never Google I/O."""
import asyncio
import json
import os
import time
import uuid
from datetime import datetime, timezone

import httpx
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from jose import jwt
from jose.utils import base64url_encode
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings, settings
from app.core.security import decode_token
from app.models.user import User
from app.services import email_login, google_auth
from tests.test_integration_demo import integrated, sign_in

CLIENT_ID = 'offline-client.apps.googleusercontent.com'
FULL_MESSAGE = '内测名额已满（上限 50 人），如需开通请联系管理员'


@pytest.fixture(scope='module')
def google_keys():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_numbers()
    encode = lambda n: base64url_encode(n.to_bytes((n.bit_length()+7)//8, 'big')).decode()
    return (key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()),
            {'kty': 'RSA', 'alg': 'RS256', 'use': 'sig', 'kid': 'offline-key', 'n': encode(public.n), 'e': encode(public.e)})


def token(keys, email='learner@gmail.com', subject=None, **changes):
    claims = {'sub': subject or 'subject-'+email, 'email': email, 'email_verified': True,
              'aud': CLIENT_ID, 'iss': 'https://accounts.google.com', 'iat': int(time.time()), 'exp': int(time.time())+3600}
    claims.update(changes)
    return jwt.encode(claims, keys[0], algorithm='RS256', headers={'kid': 'offline-key'})


@pytest_asyncio.fixture
async def google_gateway(integrated, monkeypatch, google_keys):
    requests = []
    def google(request):
        requests.append(request)
        assert str(request.url) == google_auth.JWKS_URL and request.method == 'GET'
        assert 'credential' not in str(request.url) and 'authorization' not in request.headers
        return httpx.Response(200, json={'keys': [google_keys[1]]}, headers={'Cache-Control': 'public, max-age=3600'})
    monkeypatch.setattr(settings, 'google_client_id', CLIENT_ID)
    monkeypatch.setattr(settings, 'max_registered_users', 50)
    monkeypatch.setattr(settings, 'extra_allowed_emails', '')
    async with httpx.AsyncClient(transport=httpx.MockTransport(google)) as client:
        verifier = google_auth.GoogleTokenVerifier(client)
        monkeypatch.setattr(google_auth, 'verifier', verifier)
        yield integrated, verifier, requests


async def google_login(client, keys, email='learner@gmail.com', **claims):
    # Distinct clients for the cap exercise; do not bypass production rate limiting.
    suffix = sum(email.encode()) % 250 + 1
    return await client.post('/api/auth/google', json={'credential': token(keys, email, **claims)},
                             headers={'X-Forwarded-For': f'203.0.113.{suffix}'})


def error_code(response):
    return response.json()['detail']['error_code']


async def test_google_signed_login_reuses_bearer_session_and_public_config(google_gateway, google_keys):
    (client, repo, sender, sessions), verifier, requests = google_gateway
    config = (await client.get('/api/config')).json()
    assert config['google_client_id'] == CLIENT_ID and not config['real_data_enabled']
    assert 'extra_allowed_emails' not in config
    response = await google_login(client, google_keys)
    assert response.status_code == 200, response.text
    assert response.headers['cache-control'] == 'no-store'
    user_id = decode_token(response.json()['access_token'])['sub']
    assert decode_token(response.json()['refresh_token'])['type'] == 'refresh'
    me = await client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer '+response.json()['access_token']})
    assert me.status_code == 200 and me.json()['email_verified']
    again = await client.post('/api/v1/auth/google', json={'credential': token(google_keys)})
    assert decode_token(again.json()['access_token'])['sub'] == user_id and len(requests) == 1
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 1
        user = await db.get(User, uuid.UUID(user_id))
        assert user.google_sub == 'subject-learner@gmail.com' and user.email_verified_at and not user.is_admin


@pytest.mark.parametrize('change', [
    {'aud': 'another-client'}, {'aud': [CLIENT_ID, 'another-client']}, {'iss': 'https://attacker.invalid'},
    {'exp': int(time.time())-60}, {'email_verified': False}, {'email_verified': 'true'},
    {'sub': ''}, {'email': 'invalid'}, {'iat': int(time.time())+3600},
])
async def test_google_rejects_invalid_claims_without_registration(google_gateway, google_keys, change):
    (client, _, _, sessions), _, _ = google_gateway
    credential = token(google_keys, **change)
    response = await client.post('/api/auth/google', json={'credential': credential})
    assert response.status_code == 401 and error_code(response) == 'GOOGLE_TOKEN_INVALID'
    assert credential not in response.text
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_google_wrong_signature_unknown_kid_and_malformed_requests(google_gateway, google_keys):
    (client, _, _, _), verifier, requests = google_gateway
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.get_unverified_claims(token(google_keys))
    forged = jwt.encode(claims, other, algorithm='RS256', headers={'kid': 'offline-key'})
    unknown = jwt.encode(claims, google_keys[0], algorithm='RS256', headers={'kid': 'unknown-key'})
    for value in [forged, unknown, 'not.a.jwt', jwt.encode(claims, 'offline-secret', algorithm='HS256')]:
        response = await client.post('/api/auth/google', json={'credential': value})
        assert response.status_code == 401 and value not in response.text
    for body in [{'credential': 'x'*16385}, {'credential': token(google_keys), 'admin': True}, {}]:
        response = await client.post('/api/auth/google', json=body)
        assert response.status_code == 422 and error_code(response) == 'INVALID_AUTH_REQUEST'
        assert 'eyJ' not in response.text
    assert len(requests) == 1


async def test_google_disabled_and_google_key_failure_keep_email_available(google_gateway, google_keys, monkeypatch):
    (client, _, sender, _), verifier, _ = google_gateway
    monkeypatch.setattr(settings, 'google_client_id', None)
    response = await google_login(client, google_keys)
    assert response.status_code == 404 and error_code(response) == 'GOOGLE_LOGIN_DISABLED'
    assert (await client.get('/api/config')).json()['google_client_id'] is None
    assert await sign_in(client, sender, 'fallback@gmail.com')
    monkeypatch.setattr(settings, 'google_client_id', CLIENT_ID)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as bad:
        monkeypatch.setattr(google_auth, 'verifier', google_auth.GoogleTokenVerifier(bad))
        response = await google_login(client, google_keys)
    assert response.status_code == 503 and error_code(response) == 'GOOGLE_AUTH_UNAVAILABLE'


async def test_first_50_then_51_and_existing_user_after_full(google_gateway, google_keys):
    (client, _, _, sessions), _, _ = google_gateway
    for i in range(50):
        response = await google_login(client, google_keys, f'friend{i}@gmail.com')
        assert response.status_code == 200, (i, response.text)
    response = await google_login(client, google_keys, 'friend51@gmail.com')
    assert response.status_code == 403 and error_code(response) == 'INVITE_LIMIT_REACHED'
    assert response.json()['detail']['message'] == FULL_MESSAGE
    assert (await google_login(client, google_keys, 'friend0@gmail.com')).status_code == 200
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 50


@pytest.mark.parametrize('channel', ['google', 'email'])
async def test_override_and_shared_cap_for_both_channels(google_gateway, google_keys, monkeypatch, channel):
    (client, _, sender, sessions), _, _ = google_gateway
    monkeypatch.setattr(settings, 'max_registered_users', 1)
    monkeypatch.setattr(settings, 'extra_allowed_emails', '  SPECIAL@EXAMPLE.ORG , other@example.org ')
    await google_login(client, google_keys, 'first@gmail.com')
    if channel == 'google':
        response = await google_login(client, google_keys, 'special@example.org')
        blocked = await google_login(client, google_keys, 'nope@example.org')
    else:
        assert await sign_in(client, sender, 'special@example.org')
        challenge = await client.post('/api/v1/auth/email/challenge', json={'email': 'nope@example.org'})
        blocked = await client.post('/api/v1/auth/email/verify', json={'email': 'nope@example.org',
                      'challenge_id': challenge.json()['challenge_id'], 'code': sender.last_code('nope@example.org')})
    assert blocked.status_code == 403 and error_code(blocked) == 'INVITE_LIMIT_REACHED'
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 2
    # Google can sign into an account created by email, even above the cap.
    assert (await google_login(client, google_keys, 'special@example.org')).status_code == 200


async def test_case_normalization_disabled_accounts_and_identity_collision(google_gateway, google_keys):
    (client, _, sender, sessions), _, _ = google_gateway
    headers = await sign_in(client, sender, 'linked@example.org')
    original = (await client.get('/api/v1/auth/me', headers=headers)).json()['id']
    result = await google_login(client, google_keys, 'LINKED@EXAMPLE.ORG', subject='stable-sub')
    assert decode_token(result.json()['access_token'])['sub'] == original
    conflict = await google_login(client, google_keys, 'linked@example.org', subject='different-sub')
    assert conflict.status_code == 409 and error_code(conflict) == 'ACCOUNT_MIGRATION_REQUIRED'
    async with sessions() as db, db.begin():
        user = await db.get(User, uuid.UUID(original)); user.is_active = False
    assert (await google_login(client, google_keys, 'linked@example.org', subject='stable-sub')).status_code == 403


def test_default_google_off_alpaca_selected_but_live_off():
    config = Settings(database_url='sqlite+aiosqlite://', secret_key='isolated-settings-key', _env_file=None)
    assert config.google_client_id is None and config.max_registered_users == 100
    assert config.market_data_provider == 'alpaca' and not config.alpaca_api_key and not config.alpaca_api_secret
    assert config.research_mode == 'demo' and not config.research_data_license_confirmed


@pytest.mark.postgres
@pytest.mark.parametrize('same_email', [False, True])
@pytest.mark.parametrize('cap', [50, 100])
async def test_real_pg_cross_channel_last_slot_is_atomic(monkeypatch, same_email, cap):
    url = os.environ.get('US_TEST_DATABASE_URL')
    if not url:
        pytest.skip('Real PostgreSQL registration race requires disposable US_TEST_DATABASE_URL')
    parsed = make_url(url)
    assert parsed.host in {'127.0.0.1', 'localhost', 'postgres'} and parsed.database.endswith('_test')
    schema = 'auth_cap_' + uuid.uuid4().hex
    engine = create_async_engine(url, execution_options={'schema_translate_map': {None: schema}})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(settings, 'max_registered_users', cap)
    monkeypatch.setattr(settings, 'extra_allowed_emails', '')
    try:
        async with engine.begin() as conn:
            await conn.execute(text('CREATE SCHEMA '+schema))
            await conn.run_sync(User.__table__.create)
        async with sessions() as db, db.begin():
            db.add_all([User(username='seed_'+str(i), email=f'seed{i}@example.org', hashed_password='unused',
                            email_login_address=f'seed{i}@example.org', is_active=True, is_admin=False)
                        for i in range(cap-1)])
        async def register(i):
            email = 'last@example.org' if same_email else f'last{i}@example.org'
            async with sessions() as db:
                try:
                    user = (await email_login.resolve_email_account(db, email) if i % 2 else
                            await google_auth.resolve_google_account(db, {'sub': 'last-sub' if same_email else f'sub{i}', 'email': email}))
                    return str(user.id)
                except HTTPException as exc:
                    assert exc.status_code == 403 and exc.detail['error_code'] == 'INVITE_LIMIT_REACHED'
                    return None
        results = await asyncio.gather(*(register(i) for i in range(12)))
        assert len({uid for uid in results if uid}) == 1
        assert sum(uid is not None for uid in results) == (12 if same_email else 1)
        async with sessions() as db:
            assert await db.scalar(select(func.count()).select_from(User)) == cap
    finally:
        async with engine.begin() as conn:
            await conn.execute(text('DROP SCHEMA IF EXISTS '+schema+' CASCADE'))
        await engine.dispose()


async def test_100_cap_http_binding_disabled_and_explicit_exception(google_gateway, google_keys, monkeypatch):
    """99 total rows include disabled accounts; both login channels share slot 100."""
    (client, _, sender, sessions), _, _ = google_gateway
    monkeypatch.setattr(settings, 'max_registered_users', 100)
    monkeypatch.setattr(settings, 'extra_allowed_emails', '  EXCEPTION@EXAMPLE.ORG  ')
    async with sessions() as db, db.begin():
        db.add_all([User(username=f'cap100_seed_{i}', email=f'cap100seed{i}@example.org',
            email_login_address=f'cap100seed{i}@example.org', hashed_password='unused',
            is_active=i != 0, is_admin=i == 1,
            email_verified_at=datetime.now(timezone.utc)) for i in range(99)])
    final = await google_login(client, google_keys, 'slot100@example.org')
    assert final.status_code == 200, final.text
    slot_id = decode_token(final.json()['access_token'])['sub']
    # Signing into the same verified identity with OTP never occupies slot 101.
    headers = await sign_in(client, sender, 'slot100@example.org')
    assert decode_token(headers['Authorization'].split()[1])['sub'] == slot_id
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 100
    for email in ['slot101@example.org', 'cap100seed0@example.org']:
        challenge = await client.post('/api/v1/auth/email/challenge', json={'email': email})
        assert challenge.status_code == 202
        result = await client.post('/api/v1/auth/email/verify', json={
            'email': email, 'challenge_id': challenge.json()['challenge_id'], 'code': sender.last_code(email)})
        assert result.status_code == 403
        assert error_code(result) == ('INVITE_LIMIT_REACHED' if email.startswith('slot101') else 'EMAIL_ACCOUNT_UNAVAILABLE')
        if email.startswith('slot101'):
            assert result.json()['detail']['message'] == '内测名额已满（上限 100 人），如需开通请联系管理员'
    # Existing verified administrator still needs the ordinary OTP path at capacity.
    assert await sign_in(client, sender, 'cap100seed1@example.org')
    assert (await google_login(client, google_keys, 'slot102@example.org')).status_code == 403
    assert (await google_login(client, google_keys, 'exception@example.org')).status_code == 200
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 101
