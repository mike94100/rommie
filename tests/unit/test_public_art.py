"""Game-art proxy guards: URL safety + content-type allowlist."""

import pytest

from rommie.api.v1.public import _allowed_image_content_type, _is_safe_art_url


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/cover.png",
        "http://romm:8080/media/cover.png",
        "http://192.168.1.50:8080/cover.png",  # LAN RomM hosts stay allowed
        "https://cdn.example.com/a/b.jpg?x=1",
    ],
)
def test_safe_art_urls_allowed(url):
    assert _is_safe_art_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/cover.png",
        "file:///etc/passwd",
        "http://localhost:8000/admin",
        "http://127.0.0.1:8000/secret",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/x.png",
        "not-a-url",
        "",
    ],
)
def test_unsafe_art_urls_blocked(url):
    assert _is_safe_art_url(url) is False


@pytest.mark.parametrize(
    "header,expected",
    [
        ("image/png", "image/png"),
        ("image/jpeg; charset=binary", "image/jpeg"),
        ("IMAGE/WEBP", "image/webp"),
        ("text/html", None),
        ("application/json", None),
        ("image/svg+xml", None),  # script-capable, deliberately excluded
        (None, None),
        ("", None),
    ],
)
def test_allowed_image_content_types(header, expected):
    assert _allowed_image_content_type(header) == expected
