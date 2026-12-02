"""Fail closed before starting the public, demo-only deployment."""
import os
import sys
from app.core.config import settings


def validate(config=settings):
    if config.research_mode != 'demo' or config.research_data_license_confirmed:
        raise RuntimeError('DEMO_ONLY_DEPLOYMENT_REQUIRED')
    if (config.massive_api_key or config.research_llm_api_key
            or getattr(config, 'alpaca_api_key', '') or getattr(config, 'alpaca_api_secret', '')):
        raise RuntimeError('REMOVE_REAL_DATA_KEYS_FROM_DEMO_DEPLOYMENT')
    if config.enable_create_all or config.database_connection_mode != 'direct':
        raise RuntimeError('MIGRATIONS_AND_DIRECT_DATABASE_REQUIRED')
    if len(config.secret_key) < 32 or len(config.email_verification_hmac_secret) < 32:
        raise RuntimeError('INDEPENDENT_LONG_SIGNING_KEYS_REQUIRED')
    if config.secret_key == config.email_verification_hmac_secret:
        raise RuntimeError('SIGNING_AND_EMAIL_KEYS_MUST_DIFFER')
    if not config.email_login_enabled:
        raise RuntimeError('EMAIL_LOGIN_REQUIRED')
    if config.email_provider in {'resend', 'brevo'} and config.email_api_key:
        pass
    elif config.email_provider == 'smtp' and all((config.email_smtp_host, config.email_smtp_username, config.email_smtp_password)):
        pass
    else:
        raise RuntimeError('REAL_EMAIL_PROVIDER_REQUIRED')
    if getattr(config, 'email_delivery_mode', 'inline') == 'queue' and config.email_provider != 'brevo':
        raise RuntimeError('EMAIL_QUEUE_REQUIRES_BREVO')
    if '@' not in config.email_from or config.email_from.endswith('@example.org'):
        raise RuntimeError('VERIFIED_SENDER_REQUIRED')


if __name__ == '__main__':
    validate()
    if len(sys.argv) < 2: raise SystemExit('Command required')
    os.execvp(sys.argv[1], sys.argv[1:])
