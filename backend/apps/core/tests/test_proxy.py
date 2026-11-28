from apps.core import proxy


def test_internal_headers_carry_token_and_request_id(settings, monkeypatch):
    settings.INTERNAL_TOKEN = "s3cret"
    monkeypatch.setattr(proxy, "current_request_id", lambda: "req-abc12345")
    headers = proxy.internal_headers()
    assert headers["X-Internal-Token"] == "s3cret"
    assert headers["X-Request-ID"] == "req-abc12345"


def test_no_token_header_when_unset(settings, monkeypatch):
    settings.INTERNAL_TOKEN = ""
    monkeypatch.setattr(proxy, "current_request_id", lambda: None)
    assert "X-Internal-Token" not in proxy.internal_headers()
