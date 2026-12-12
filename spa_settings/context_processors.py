from .models import SpaSettings


def spa_settings_processor(request):
    """Exposes global configurable spa settings to every template."""
    try:
        settings_obj = SpaSettings.get_settings()
    except Exception:
        settings_obj = None
    return {'spa_settings': settings_obj}
