"""Middleware chain (nfr-design-patterns 1.1, 1.2; U1-S2 to U1-S8), incl. Codespaces cases."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from closetcast.security.middleware import SECURITY_HEADERS
from tests.integration.support import (
    CODESPACE_HOST,
    CODESPACE_ORIGIN,
    LOCAL,
    TEST_UPLOAD_LIMIT,
    build_client,
)

ECHO = {"name": "a", "count": 1}


def assert_security_headers(response: object) -> None:
    headers = response.headers  # type: ignore[attr-defined]
    for name, value in SECURITY_HEADERS.items():
        assert headers.get(name) == value, name
    assert "access-control-allow-origin" not in headers
    assert len(headers["x-request-id"]) == 32


# ------------------------------------------------------------------ headers and IDs


def test_headers_on_success(client: TestClient) -> None:
    assert_security_headers(client.get("/health"))


@pytest.mark.parametrize(
    ("method", "path", "kwargs", "status"),
    [
        ("GET", "/health", {"headers": {"host": "evil.example"}}, 400),
        ("GET", "/nope", {}, 404),
        ("POST", "/api/test/echo", {"json": ECHO}, 403),
        ("GET", "/api/test/boom", {}, 500),
        ("GET", "/test/boom", {}, 500),
    ],
)
def test_headers_on_errors_including_catcher_built_500(
    client: TestClient, method: str, path: str, kwargs: dict[str, object], status: int
) -> None:
    response = client.request(method, path, **kwargs)  # type: ignore[arg-type]
    assert response.status_code == status
    assert_security_headers(response)


def test_request_id_is_new_and_incoming_id_ignored(client: TestClient) -> None:
    a = client.get("/health", headers={"X-Request-ID": "attacker-chosen"})
    b = client.get("/health")
    assert a.headers["x-request-id"] != "attacker-chosen"
    assert a.headers["x-request-id"] != b.headers["x-request-id"]


def test_no_cors_even_with_origin(client: TestClient) -> None:
    response = client.post("/api/test/echo", json=ECHO, headers={"Origin": LOCAL})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


# ------------------------------------------------------------------ Host allowlist


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "LOCALHOST:8000"])
def test_allowed_hosts(client: TestClient, host: str) -> None:
    assert client.get("/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize(
    "host", ["evil.example", "127.0.0.1", "localhost:9999", "127.0.0.1:8000.evil.example", ""]
)
def test_rejected_hosts(client: TestClient, host: str) -> None:
    response = client.get("/health", headers={"host": host})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "HOST_NOT_ALLOWED"


def test_forwarded_host_never_widens_the_allowlist(client: TestClient) -> None:
    bad = client.get(
        "/health", headers={"host": "evil.example", "X-Forwarded-Host": "127.0.0.1:8000"}
    )
    assert bad.status_code == 400
    good = client.get(
        "/health", headers={"X-Forwarded-Host": "evil.example", "Forwarded": "host=evil.example"}
    )
    assert good.status_code == 200


def test_host_is_checked_before_origin(client: TestClient) -> None:
    response = client.post(
        "/api/test/echo",
        json=ECHO,
        headers={"host": "evil.example", "Origin": "https://evil.example"},
    )
    assert response.json()["detail"]["code"] == "HOST_NOT_ALLOWED"


# ------------------------------------------------------------------ body limits


def test_declared_body_over_default_limit(client: TestClient) -> None:
    response = client.post(
        "/api/test/echo",
        content=b"x" * (1024 * 1024 + 1),
        headers={"Origin": LOCAL, "content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "BODY_TOO_LARGE"


def test_streamed_body_over_limit_without_content_length(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(3):
            yield b"x" * (512 * 1024)

    response = client.post(
        "/api/test/echo",
        content=chunks(),
        headers={"Origin": LOCAL, "content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "BODY_TOO_LARGE"


def test_route_specific_limit(client: TestClient) -> None:
    ok = client.post(
        "/api/test/upload", content=b"x" * (TEST_UPLOAD_LIMIT - 10), headers={"Origin": LOCAL}
    )
    assert ok.status_code == 200 and ok.json() == {"bytes": TEST_UPLOAD_LIMIT - 10}
    too_big = client.post(
        "/api/test/upload", content=b"x" * (TEST_UPLOAD_LIMIT + 1), headers={"Origin": LOCAL}
    )
    assert too_big.status_code == 413


# ------------------------------------------------------------------ Origin check


@pytest.mark.parametrize("origin", [LOCAL, "http://localhost:8000", "HTTP://LOCALHOST:8000"])
def test_allowed_origins(client: TestClient, origin: str) -> None:
    assert client.post("/api/test/echo", json=ECHO, headers={"Origin": origin}).status_code == 200


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "https://evil.example",
        "http://127.0.0.1:9999",
        "http://127.0.0.1",
        "https://127.0.0.1:8000",
        CODESPACE_ORIGIN,
    ],
)
def test_rejected_origins(client: TestClient, origin: str | None) -> None:
    headers = {"Origin": origin} if origin is not None else {}
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.request(method, "/api/test/echo", json=ECHO, headers=headers)
        assert response.status_code == 403, method
        assert response.json()["detail"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_safe_methods_need_no_origin(client: TestClient) -> None:
    assert client.get("/health").status_code == 200


# ------------------------------------------------------------------ Codespaces


@pytest.fixture
def codespace_client(tmp_path: Path) -> Iterator[TestClient]:
    with build_client(tmp_path, trusted_origin=CODESPACE_ORIGIN, base_url=CODESPACE_ORIGIN) as c:
        yield c


def test_codespaces_forwarded_request_is_accepted(codespace_client: TestClient) -> None:
    get = codespace_client.get("/health", headers={"host": CODESPACE_HOST})
    assert get.status_code == 200
    post = codespace_client.post(
        "/api/test/echo", json=ECHO, headers={"host": CODESPACE_HOST, "Origin": CODESPACE_ORIGIN}
    )
    assert post.status_code == 200
    # the proxy may also deliver the local Host; both stay allowed
    local = codespace_client.post(
        "/api/test/echo", json=ECHO, headers={"host": "localhost:8000", "Origin": CODESPACE_ORIGIN}
    )
    assert local.status_code == 200


@pytest.mark.parametrize(
    "origin",
    [
        "https://other-space-8000.app.github.dev",
        "https://fluffy-space-guide-9w5x-3000.app.github.dev",
        f"{CODESPACE_ORIGIN}:443",
        "http://" + CODESPACE_HOST,
    ],
)
def test_other_codespace_origins_rejected(codespace_client: TestClient, origin: str) -> None:
    response = codespace_client.post(
        "/api/test/echo", json=ECHO, headers={"host": CODESPACE_HOST, "Origin": origin}
    )
    assert response.status_code == 403


def test_other_codespace_host_rejected(codespace_client: TestClient) -> None:
    response = codespace_client.get("/health", headers={"host": "other-space-8000.app.github.dev"})
    assert response.status_code == 400


def test_codespace_rejected_without_trusted_origin(tmp_path: Path) -> None:
    with build_client(tmp_path, base_url=CODESPACE_ORIGIN) as c:
        host = c.get("/health", headers={"host": CODESPACE_HOST})
        assert host.status_code == 400
        origin = c.post(
            "/api/test/echo",
            json=ECHO,
            headers={"host": "127.0.0.1:8000", "Origin": CODESPACE_ORIGIN},
        )
        assert origin.status_code == 403


# ------------------------------------------------------------------ request log line


def request_logs(caplog: pytest.LogCaptureFixture) -> list[object]:
    return [r for r in caplog.records if r.getMessage() == "request"]


def test_request_log_records_received_host_origin_and_tokens(
    codespace_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("INFO"):
        codespace_client.post(
            "/api/test/echo?q=secret-query",
            json=ECHO,
            headers={"host": CODESPACE_HOST, "Origin": CODESPACE_ORIGIN},
        )
        codespace_client.get("/health", headers={"host": "evil.example:8000"})
    accepted, rejected = request_logs(caplog)
    assert vars(accepted)["host"] == CODESPACE_HOST
    assert vars(accepted)["origin"] == CODESPACE_ORIGIN
    assert vars(accepted)["status"] == 200 and vars(accepted)["path"] == "/api/test/echo"
    assert (vars(accepted)["llm_calls"], vars(accepted)["tokens_in"]) == (0, 0)
    assert "secret-query" not in str(vars(accepted))
    assert vars(rejected)["host"] == "evil.example:8000" and vars(rejected)["origin"] == ""
    assert vars(rejected)["error_code"] == "HOST_NOT_ALLOWED"


def test_logged_headers_are_capped(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO"):
        client.post("/api/test/echo", json=ECHO, headers={"Origin": "https://" + "a" * 500})
    (record,) = request_logs(caplog)
    assert len(vars(record)["origin"]) == 200
