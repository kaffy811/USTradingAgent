from types import SimpleNamespace
import pytest
from app.demo_preflight import validate


def config(**changes):
    return SimpleNamespace(**({'research_mode': 'demo', 'research_data_license_confirmed': False,
        'massive_api_key': '', 'research_llm_api_key': '', 'enable_create_all': False,
        'database_connection_mode': 'direct', 'secret_key': 's'*40,
        'email_verification_hmac_secret': 'h'*40, 'email_login_enabled': True,
        'email_provider': 'resend', 'email_api_key': 'isolated-provider-placeholder',
        'email_from': 'US Demo <noreply@mail.us.aastock.cloud>'} | changes))


def test_public_demo_requires_real_email_and_no_live_data():
    validate(config())
    for changes in ({'research_mode': 'live'}, {'research_data_license_confirmed': True},
                    {'research_llm_api_key': 'unexpected'}, {'email_provider': 'fake'},
                    {'email_api_key': ''}, {'enable_create_all': True},
                    {'secret_key': 'short'}, {'email_verification_hmac_secret': 's'*40}):
        with pytest.raises(RuntimeError): validate(config(**changes))
