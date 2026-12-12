"""Application settings (LC1; U1-S2, U1-S4, U1-S6, U1-S12, U1-S13).

Settings come from the environment and the gitignored ``.env`` file. They are loaded
once at startup and passed in explicitly (never read globally), so tests can build
their own. ``TRUSTED_ORIGIN`` and ``OPENAI_BASE_URL`` are parsed strictly: an invalid
value stops startup.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

from pydantic import (
    Field,
    SecretStr,
    ValidationError,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

BIND_HOST = "127.0.0.1"  # the server never binds to another interface (U1-S3)
LOCAL_HOSTNAMES = ("127.0.0.1", "localhost")

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_TRUSTED_ORIGIN_RE = re.compile(
    rf"^https://(?P<host>{_LABEL}(?:\.{_LABEL})*)(?::(?P<port>[1-9][0-9]{{0,4}}))?$"
)
_HEADER_SAFE_RE = re.compile(r"^[\x20-\x7e]*$")

OPENAI_ADDRESS = "https://api.openai.com/v1"
_LOCAL_AI_ADDRESS_RE = re.compile(
    r"^http://(?P<host>localhost|127\.0\.0\.1)"
    r"(?::(?P<port>[1-9][0-9]{0,4}))?"
    r"(?P<path>(?:/[A-Za-z0-9_~-][A-Za-z0-9._~-]*)*)/?$"
)


class SettingsError(Exception):
    """Invalid configuration. The message names the settings, never their values."""


def parse_trusted_origin(value: str) -> str | None:
    """Return the normalized exact HTTPS origin, or None when empty.

    Accepted: ``https://host`` or ``https://host:port`` where host is a DNS name.
    Rejected: other schemes, paths (including a trailing "/"), queries, fragments,
    user info, wildcards, IP literals with brackets, whitespace and ports above 65535.
    Scheme and host are lowercased for exact comparison (nfr-design-patterns 1.2).
    """
    text = value.strip()
    if not text:
        return None
    if text != value:
        raise ValueError("must not contain surrounding spaces")
    lowered = text.lower()
    match = _TRUSTED_ORIGIN_RE.fullmatch(lowered)
    if match is None:
        raise ValueError(
            "must be an exact https:// origin such as "
            "https://<codespace-name>-8000.app.github.dev "
            "(no path, query, trailing slash or wildcard)"
        )
    port = match.group("port")
    if port is not None and int(port) > 65535:
        raise ValueError("port must be at most 65535")
    if port == "443":  # browsers omit the default port in Origin; keep one exact form
        return f"https://{match.group('host')}"
    return lowered


@dataclass(frozen=True)
class AIAddress:
    """Where AI requests go: OpenAI itself, or a server on this computer."""

    kind: Literal["openai", "local"]
    url: str


def parse_ai_address(value: str) -> AIAddress:
    """Parse ``OPENAI_BASE_URL`` (U2-S2, U2-S3). Empty means OpenAI.

    Accepted: exactly ``https://api.openai.com/v1``, or ``http://localhost`` /
    ``http://127.0.0.1`` with an optional port and path (for example Ollama). Any other
    host is rejected, because photos would be sent to it. That includes look-alikes such
    as ``http://localhost.example.com`` and ``http://127.0.0.1@example.com``.
    """
    if value == "" or value == OPENAI_ADDRESS:
        return AIAddress("openai", OPENAI_ADDRESS)
    match = _LOCAL_AI_ADDRESS_RE.fullmatch(value)
    if match is None:
        raise ValueError(
            f"must be {OPENAI_ADDRESS} or an address on this computer such as "
            "http://127.0.0.1:11434/v1"
        )
    port = match.group("port")
    if port is not None and int(port) > 65535:
        raise ValueError("port must be at most 65535")
    return AIAddress("local", value.removesuffix("/"))


class Settings(BaseSettings):
    """U1 settings table (tech-stack-decisions.md section 3)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        frozen=True,
    )

    openai_api_key: SecretStr | None = None
    openai_base_url: str = OPENAI_ADDRESS
    openai_model_fast: str = Field(default="gpt-6-luna", min_length=1, max_length=100)
    openai_model_agent: str = Field(default="gpt-6.2-sol", min_length=1, max_length=100)
    openai_timeout_fast_s: float = Field(default=30.0, gt=0, le=300)
    openai_timeout_agent_s: float = Field(default=45.0, gt=0, le=300)
    ai_request_deadline_s: float = Field(default=60.0, gt=0, le=600)
    port: int = Field(default=8000, ge=1, le=65535)
    trusted_origin: str | None = None
    nominatim_contact: str = Field(default="", max_length=200)
    job_concurrency_tag_photo: int = Field(default=3, ge=1, le=10)
    job_concurrency_plan_trip: int = Field(default=1, ge=1, le=10)
    debug: bool = False
    data_dir: Path = Path("data")

    @field_validator("openai_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("openai_base_url")
    @classmethod
    def _check_ai_address(cls, value: str) -> str:
        return parse_ai_address(value).url

    @field_validator("trusted_origin", mode="before")
    @classmethod
    def _parse_trusted_origin(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be text")
        return parse_trusted_origin(value)

    @field_validator("openai_model_fast", "openai_model_agent", "nominatim_contact")
    @classmethod
    def _header_safe(cls, value: str) -> str:
        # These values end up in HTTP headers or request bodies: printable ASCII only.
        if not _HEADER_SAFE_RE.fullmatch(value):
            raise ValueError("must be printable ASCII without line breaks")
        return value

    # ------------------------------------------------------------------ derived

    @property
    def ai_address(self) -> AIAddress:
        return parse_ai_address(self.openai_base_url)

    @property
    def llm_configured(self) -> bool:
        """A key is set, or the AI runs on this computer and needs none (U2-S4)."""
        return self.openai_api_key is not None or self.ai_address.kind == "local"

    @cached_property
    def allowed_origins(self) -> frozenset[str]:
        """``http://127.0.0.1:<port>``, ``http://localhost:<port>`` and TRUSTED_ORIGIN."""
        origins = {f"http://{host}:{self.port}" for host in LOCAL_HOSTNAMES}
        if self.trusted_origin:
            origins.add(self.trusted_origin)
        return frozenset(origins)

    @cached_property
    def allowed_hosts(self) -> frozenset[str]:
        """Exact ``Host`` header values accepted (U1-S4), lowercase."""
        hosts = {f"{host}:{self.port}" for host in LOCAL_HOSTNAMES}
        if self.trusted_origin:
            hosts.add(self.trusted_origin.removeprefix("https://"))
        return frozenset(hosts)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "closetcast.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    def describe(self) -> dict[str, object]:
        """Safe summary for the startup log. Never includes the key (U1-S12)."""
        return {
            "port": self.port,
            "allowed_origins": sorted(self.allowed_origins),
            "llm_configured": self.llm_configured,
            "ai_address": self.ai_address.kind,
            "model_fast": self.openai_model_fast,
            "model_agent": self.openai_model_agent,
            "debug": self.debug,
        }


def load_settings(**overrides: Any) -> Settings:
    """Load settings, turning validation errors into a clear ``SettingsError``.

    The message lists each invalid setting and the problem, never the submitted value,
    so a mistyped key is not echoed to the console.
    """
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        problems = []
        for error in exc.errors(include_input=False, include_url=False):
            name = ".".join(str(part) for part in error["loc"]).upper() or "settings"
            problems.append(f"{name}: {error['msg']}")
        raise SettingsError("Invalid settings in .env: " + "; ".join(problems)) from None
