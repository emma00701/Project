"""All U3 use-case configs, for the container to register (U3 NFR design C3-11)."""

from __future__ import annotations

from closetcast.agent.prompts.daily import DAILY, REFINE_DAILY
from closetcast.agent.prompts.occasion import OCCASION, REFINE_OCCASION

U3_USE_CASES = (DAILY, OCCASION, REFINE_DAILY, REFINE_OCCASION)
