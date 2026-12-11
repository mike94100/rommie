"""Admin settings view: env-locked + secret paths semantics."""

from rommie.api.v1.admin import _flatten, _settings_view
from rommie.config import get_settings


def test_flatten_nested_dict():
    assert _flatten({"a": {"b": 1, "c": {"d": 2}}, "e": 3}) == {
        "a.b": 1,
        "a.c.d": 2,
        "e": 3,
    }


def test_view_redacts_secrets_and_locks_env_keys(monkeypatch):
    monkeypatch.setenv("ROMMIE_CONFIG_PATH", "/dev/null")
    monkeypatch.setenv("ROMMIE_APP__NAME", "LockedName")
    get_settings.cache_clear()
    try:
        view = _settings_view()
    finally:
        get_settings.cache_clear()

    assert view.fields["app.name"].value == "LockedName"
    assert view.fields["app.name"].locked is True

    secret = view.fields["auth.session.secret"]
    assert secret.secret is True
    assert secret.value is None
    assert secret.locked is True

    assert view.fields["auth.admin_api_key"].secret is True
    assert view.fields["auth.admin_api_key"].value is None
    # Non-editable infra keys are locked too.
    assert view.fields["database.pool_size"].locked is True
