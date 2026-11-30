"""CI-only mail capture. Never imported by the deployed application."""
import json
import os
from pathlib import Path
from app.core.config import settings
from app.services import email_login

assert os.environ.get('CI') == 'true' and settings.app_env == 'test'
assert settings.research_mode == 'demo' and settings.email_provider == 'fake'


class LocalOutbox:
    async def send_verification(self, to_email, code):
        # Outside uploaded artifacts; no HTTP endpoint and no code in logs.
        path = Path(os.environ['US_ACCEPTANCE_OUTBOX'])
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as out:
            json.dump({'email': to_email, 'code': code}, out)


email_login.get_email_sender = LocalOutbox
from app.main import app  # noqa: E402,F401
