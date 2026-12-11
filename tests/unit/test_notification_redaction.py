"""Apprise URLs embed credentials — only the scheme may reach the database."""

from rommie.tasks.notifications import _redact_apprise_urls


def test_redacts_tokens_passwords_and_userinfo():
    urls = [
        "discord://webhook_id/secret-token",
        "mailto://user:smtp-pass@smtp.gmail.com?to=admin@example.com",
        "gotify://push.example.com/TOKEN123",
    ]
    redacted = _redact_apprise_urls(urls)

    assert redacted == ["discord://***", "mailto://***", "gotify://***"]
    joined = " ".join(redacted)
    for secret in ("secret-token", "smtp-pass", "TOKEN123", "user", "admin@example.com"):
        assert secret not in joined


def test_redacts_missing_or_empty():
    assert _redact_apprise_urls(None) == []
    assert _redact_apprise_urls([]) == []
    assert _redact_apprise_urls(["not a url"]) == ["***"]
