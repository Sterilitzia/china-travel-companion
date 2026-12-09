"""Read only allowlisted settings; never write or expose credentials."""
import os
from pathlib import Path
from dotenv import dotenv_values
from .llm import OPENROUTER_BASE_URL, DEFAULT_MODEL

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('LLM_API_KEY', 'LLM_BASE_URL', 'LLM_MODEL', 'LLM_FALLBACK_MODELS', 'MENU_OCR_MODELS', 'MENU_CHECK_MODELS', 'MENU_TRANSLATE_MODEL', 'SCREEN_MODELS', 'STT_MODELS', 'PLACES_MODELS', 'AMAP_KEY')

def settings():
    local = dotenv_values(ROOT / '.env') if (ROOT / '.env').is_file() else {}
    legacy_path = os.getenv('TRIPSTEP_LEGACY_ENV') or local.get('TRIPSTEP_LEGACY_ENV')
    enabled = os.getenv('TRIPSTEP_USE_LEGACY_ENV', local.get('TRIPSTEP_USE_LEGACY_ENV') or '0') == '1'
    path = Path(legacy_path) if legacy_path else None
    legacy = dotenv_values(path) if enabled and path and path.is_file() else {}
    values = {k: os.getenv(k) or local.get(k) or legacy.get(k) or '' for k in KEYS}
    values['LLM_BASE_URL'] = values['LLM_BASE_URL'] or OPENROUTER_BASE_URL
    values['LLM_MODEL'] = values['LLM_MODEL'] or DEFAULT_MODEL
    return values
