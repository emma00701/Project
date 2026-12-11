"""Use-case configurations for the agent engine (LC11; domain-entities 4).

Units add their configs (``daily``, ``occasion``, ``trip``, ``refine``,
``gap_details``) to the registry built by the container.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from pydantic import BaseModel

from closetcast.domain.models import ModelRole

MAX_TOOL_CALLS = 8  # FR-9.2: the same for every use case


@dataclass(frozen=True)
class UseCaseConfig[T: BaseModel]:
    name: str
    system_prompt: str
    allowed_tools: frozenset[str]
    output_schema: type[T]
    model_role: ModelRole = ModelRole.AGENT
    max_tool_calls: ClassVar[int] = MAX_TOOL_CALLS


class UseCaseRegistry:
    def __init__(self, known_tools: frozenset[str] | None = None) -> None:
        self._configs: dict[str, UseCaseConfig[Any]] = {}
        self._known_tools = known_tools

    def add(self, config: UseCaseConfig[Any]) -> None:
        if config.name in self._configs:
            raise ValueError(f"use case already registered: {config.name}")
        if self._known_tools is not None and not config.allowed_tools <= self._known_tools:
            unknown = sorted(config.allowed_tools - self._known_tools)
            raise ValueError(f"use case {config.name} allows unknown tools: {unknown}")
        self._configs[config.name] = config

    def get(self, name: str) -> UseCaseConfig[Any]:
        return self._configs[name]

    def names(self) -> list[str]:
        return sorted(self._configs)
