"""Settings: origin parsing, allowed sets, invalid values stop startup (U1-S2 to U1-S6)."""

from __future__ import annotations

from pathlib import Path

import pytest

from closetcast.config import (
    OPENAI_ADDRESS,
    Settings,
    SettingsError,
    load_settings,
    parse_ai_address,
    parse_trusted_origin,
)
from tests.support.settings import make_settings

CODESPACE = "https://fluffy-space-guide-9w5x-8000.app.github.dev"


def test_defaults(tmp_path: Path) -> None:
    s = make_settings(tmp_path)
    assert s.port == 8000
    assert s.trusted_origin is None
    assert not s.llm_configured
    assert s.openai_model_fast == "gpt-6-luna"
    assert s.openai_model_agent == "gpt-6.2-sol"
    assert s.allowed_origins == {"http://127.0.0.1:8000", "http://localhost:8000"}
    assert s.allowed_hosts == {"127.0.0.1:8000", "localhost:8000"}
    assert s.database_path == tmp_path / "closetcast.db"


def test_codespaces_origin_adds_exactly_one_origin_and_host(tmp_path: Path) -> None:
    s = make_settings(tmp_path, trusted_origin=CODESPACE)
    assert s.allowed_origins == {"http://127.0.0.1:8000", "http://localhost:8000", CODESPACE}
    assert s.allowed_hosts == {
        "127.0.0.1:8000",
        "localhost:8000",
        "fluffy-space-guide-9w5x-8000.app.github.dev",
    }


def test_port_changes_local_entries(tmp_path: Path) -> None:
    s = make_settings(tmp_path, port=8123)
    assert "http://localhost:8123" in s.allowed_origins
    assert "127.0.0.1:8123" in s.allowed_hosts


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", None),
        (CODESPACE, CODESPACE),
        ("HTTPS://Example.COM", "https://example.com"),
        ("https://example.com:8443", "https://example.com:8443"),
        ("https://example.com:443", "https://example.com"),
    ],
)
def test_trusted_origin_accepted(value: str, expected: str | None) -> None:
    assert parse_trusted_origin(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com",
        "https://example.com/",
        "https://example.com/path",
        "https://example.com?x=1",
        "https://example.com#frag",
        "https://user@example.com",
        "https://*.app.github.dev",
        "https://example.com:0",
        "https://example.com:99999",
        "https://exa mple.com",
        " https://example.com",
        "https://example.com,https://other.com",
        "https://[::1]",
        "example.com",
        "https://-bad.com",
        "null",
    ],
)
def test_trusted_origin_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        parse_trusted_origin(value)


def test_invalid_setting_stops_startup_without_echoing_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TRUSTED_ORIGIN", "https://*.secret-looking-value.dev")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(SettingsError) as exc:
        load_settings(_env_file=None)
    message = str(exc.value)
    assert "TRUSTED_ORIGIN" in message
    assert "secret-looking-value" not in message


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PORT", "0"),
        ("PORT", "abc"),
        ("OPENAI_TIMEOUT_FAST_S", "0"),
        ("JOB_CONCURRENCY_TAG_PHOTO", "0"),
        ("NOMINATIM_CONTACT", "me\r\nX-Injected: 1"),
        ("DEBUG", "maybe"),
    ],
)
def test_invalid_values_raise_settings_error(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError) as exc:
        load_settings(_env_file=None)
    assert name in str(exc.value)


def test_key_from_env_file_is_secret_and_never_described(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=sk-test-not-real\nTRUSTED_ORIGIN=\n", encoding="utf-8")
    s = Settings(_env_file=env_file, data_dir=tmp_path)
    assert s.llm_configured
    assert s.openai_api_key is not None
    assert s.openai_api_key.get_secret_value() == "sk-test-not-real"
    assert "sk-test" not in repr(s)
    assert "sk-test" not in str(s.describe())
    assert s.trusted_origin is None


def test_blank_key_means_not_configured(tmp_path: Path) -> None:
    assert not make_settings(tmp_path, openai_api_key="   ").llm_configured


@pytest.mark.parametrize(
    ("value", "kind", "url"),
    [
        ("", "openai", OPENAI_ADDRESS),
        (OPENAI_ADDRESS, "openai", OPENAI_ADDRESS),
        ("http://127.0.0.1:11434/v1", "local", "http://127.0.0.1:11434/v1"),
        ("http://localhost:11434/v1/", "local", "http://localhost:11434/v1"),
        ("http://localhost", "local", "http://localhost"),
    ],
)
def test_ai_address_accepted(value: str, kind: str, url: str) -> None:
    address = parse_ai_address(value)
    assert (address.kind, address.url) == (kind, url)


@pytest.mark.parametrize(
    "value",
    [
        "http://api.openai.com/v1",
        "https://api.openai.com/v1/",
        "https://api.openai.com",
        "https://api.openai.com.example.com/v1",
        "https://example.com/v1",
        "http://localhost.example.com/v1",
        "http://127.0.0.1.example.com/v1",
        "http://127.0.0.1@example.com/v1",
        "http://user:pw@localhost/v1",
        "http://localhost:11434@example.com/v1",
        "http://localhost\\@example.com/v1",
        "http://0.0.0.0:11434/v1",
        "http://192.168.1.5:11434/v1",
        "http://localhost:0/v1",
        "http://localhost:99999/v1",
        "http://localhost/v1?to=example.com",
        "http://localhost/v1#x",
        "http://localhost/../v1",
        "https://localhost/v1",
        "localhost:11434/v1",
        " http://localhost/v1",
        "http://localhost/v1\n",
    ],
)
def test_ai_address_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        parse_ai_address(value)


def test_invalid_ai_address_stops_startup_without_echoing_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost.secret-looking-value.dev/v1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(SettingsError) as exc:
        load_settings(_env_file=None)
    assert "OPENAI_BASE_URL" in str(exc.value)
    assert "secret-looking-value" not in str(exc.value)


def test_local_ai_is_configured_without_a_key(tmp_path: Path) -> None:
    s = make_settings(tmp_path, openai_base_url="http://127.0.0.1:11434/v1")
    assert s.openai_api_key is None
    assert s.llm_configured
    assert s.describe()["ai_address"] == "local"
    assert make_settings(tmp_path).describe()["ai_address"] == "openai"
