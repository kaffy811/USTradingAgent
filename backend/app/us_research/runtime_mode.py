"""One effective mode for identity, admission, tools, model and UI."""
from app.core.config import settings


def effective_mode(config=None):
    config = settings if config is None else config
    if (config.research_mode == 'live' and config.research_data_license_confirmed
            and config.massive_api_key and config.research_llm_api_key and config.research_llm_model
            and config.research_llm_model!='demo-v1'):
        return 'live'
    return 'demo'
