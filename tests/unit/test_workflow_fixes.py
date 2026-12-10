"""Regression tests for config precedence, beat scheduling, and log buffering."""

import logging
from datetime import timedelta

import pytest

from rommie.config import Settings


def test_env_var_overrides_toml_value(tmp_path, monkeypatch):
    """ROMMIE_* env vars must win over config.toml (documented behaviour)."""
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        '[app]\nname = "FromToml"\n\n[auth]\nmode = "multi"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ROMMIE_AUTH__MODE", "single")
    monkeypatch.setenv("ROMMIE_AUTH__OIDC__SCOPES", "openid,profile")

    settings = Settings.from_toml(config_path)

    assert settings.app.name == "FromToml"
    assert settings.auth.mode == "single"
    assert settings.auth.oidc.scopes == ["openid", "profile"]


def test_cron_parser_accepts_common_forms():
    from rommie.celery_app import _crontab_from_expression

    daily = _crontab_from_expression("0 3 * * *")
    assert sorted(daily.minute) == [0]
    assert sorted(daily.hour) == [3]

    stepped = _crontab_from_expression("*/15 1-5 * * 1")
    assert sorted(stepped.minute) == [0, 15, 30, 45]
    assert sorted(stepped.hour) == [1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    "expression",
    ["", "0 3 * *", "0 3 * * * *", "soon * * * *", "0 @ * * *"],
)
def test_cron_parser_rejects_invalid(expression):
    from rommie.celery_app import _crontab_from_expression

    with pytest.raises(ValueError):
        _crontab_from_expression(expression)


def test_beat_schedule_config_overlay(monkeypatch):
    from rommie.celery_app import _build_beat_schedule, settings

    original = settings.celery.beat_schedule
    monkeypatch.setattr(
        settings.celery,
        "beat_schedule",
        {
            "my-job": {
                "task": "rommie.tasks.cleanup.cleanup_expired_sessions_task",
                "schedule": 3600,
            },
            "bad-job": {"schedule": 60},  # no task: ignored
        },
    )
    try:
        schedule = _build_beat_schedule()
    finally:
        monkeypatch.setattr(settings.celery, "beat_schedule", original)

    assert "romm-full-sync" in schedule
    assert schedule["my-job"]["schedule"] == timedelta(seconds=3600)
    assert "bad-job" not in schedule


def test_ring_buffer_handler_keeps_recent_records():
    from rommie.utils.logging import RingBufferHandler, get_recent_logs

    handler = RingBufferHandler(capacity=3)
    for i in range(5):
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg=f"message {i}",
            args=(),
            exc_info=None,
        )
        handler.emit(record)

    recent = handler.recent(10)
    assert [r["message"] for r in recent] == ["message 2", "message 3", "message 4"]
    assert all(r["logger"] == "test.logger" for r in recent)
    assert isinstance(get_recent_logs(5), list)
