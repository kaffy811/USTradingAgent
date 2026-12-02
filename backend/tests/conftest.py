import os
import pytest
import httpx
os.environ.setdefault('DATABASE_URL','postgresql+asyncpg://offline:offline@127.0.0.1:65432/us_offline_test')
os.environ.setdefault('SECRET_KEY','isolated-unit-tests-only-not-for-running-a-public-server')
os.environ.setdefault('APP_ENV','test')
os.environ.setdefault('ENABLE_CREATE_ALL','false')


@pytest.fixture(autouse=True)
def no_paid_http(monkeypatch):
    # Offline fixtures must not depend on an operator's environment SOCKS proxy
    # or its optional packages. Network transport remains forbidden below.
    original_init = httpx.AsyncClient.__init__
    def isolated_init(self, *args, **kwargs):
        kwargs.setdefault('trust_env', False)
        original_init(self, *args, **kwargs)
    monkeypatch.setattr(httpx.AsyncClient, '__init__', isolated_init)
    async def denied(*args, **kwargs):
        raise AssertionError('External HTTP is forbidden in tests; use MockTransport')
    monkeypatch.setattr(httpx.AsyncHTTPTransport, 'handle_async_request', denied)
