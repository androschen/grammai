"""Installed-only source-language assignments; never load or download during selection."""
from dataclasses import replace
from core.speech_models import TITLES, selected_id, installed, configure

LANGUAGES = (('zh', 'Chinese'), ('th', 'Thai'), ('en', 'English'),
             ('id', 'Indonesian'), ('auto', 'Auto / mixed'))


def clean_assignments(value):
    if not isinstance(value, dict):
        return {}
    return {key: model for key, model in value.items()
            if key in dict(LANGUAGES) and isinstance(model, str)
            and model in (*TITLES, 'external')}


def assigned_id(config):
    if not config.speech_profiles_enabled:
        return selected_id(config)
    key = config.source_language if config.source_language in ('zh', 'th', 'en', 'id') else 'auto'
    return clean_assignments(config.speech_language_models).get(key, selected_id(config))


def validate_profiles(config):
    if not config.speech_profiles_enabled:
        return
    for language, model in clean_assignments(config.speech_language_models).items():
        if model == 'external':
            if selected_id(config) != 'external':
                raise ValueError('Choose an installed model for '+dict(LANGUAGES)[language]+'.')
        elif not installed(model, config):
            raise ValueError(dict(LANGUAGES)[language]+': saved speech model or runtime is missing. Choose an installed model.')
    # Reject malformed assignments instead of silently applying a different choice.
    if config.speech_language_models != clean_assignments(config.speech_language_models):
        raise ValueError('Invalid language model assignment. Choose an installed model.')


def effective_config(config, strict=False):
    """Return an independent runtime config, retaining the global choice as fallback."""
    runtime = replace(config, speech_profiles_enabled=False,
                      speech_language_models=dict(config.speech_language_models))
    if not config.speech_profiles_enabled:
        return runtime, ''
    identifier = assigned_id(config)
    if identifier == 'external':
        return runtime, ''
    try:
        return configure(runtime, identifier), ''
    except (ValueError, OSError) as exc:
        if strict:
            raise ValueError('Selected language profile is unavailable: '+str(exc)) from exc
        fallback = selected_id(config)
        if fallback in TITLES:
            runtime = configure(runtime, fallback)
        note = TITLES.get(identifier, identifier)+' unavailable; using shared '+TITLES.get(fallback, 'current model')+'.'
        return runtime, note


def runtime_key(config):
    """Include profile routing without doing model IO on the UI thread."""
    from core.speech_models import speech_key
    return (speech_key(config), assigned_id(config))
