"""One effective mode for identity, admission, tools, model and UI."""
from app.core.config import settings


def effective_mode(config=None):
    config = settings if config is None else config
    provider = getattr(config, 'market_data_provider', 'massive')
    market_ready = (bool(getattr(config, 'alpaca_api_key', '') and getattr(config, 'alpaca_api_secret', '')
                         and getattr(config, 'massive_api_key', ''))
                    if provider == 'alpaca' else bool(config.massive_api_key) if provider == 'massive' else False)
    if (config.research_mode == 'live' and config.research_data_license_confirmed
            and market_ready and config.research_llm_api_key and config.research_llm_model
            and config.research_llm_model!='demo-v1'):
        return 'live'
    return 'demo'
