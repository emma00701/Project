"""Refinement use cases, one config per plan kind (U3 business-logic-model 1).

The application design's single REFINE use case is one config per output shape:
``refine_daily`` and ``refine_occasion`` here; U4 adds ``refine_trip``.
"""

from __future__ import annotations

from closetcast.agent.prompts.daily import REFINE_DAILY
from closetcast.agent.prompts.occasion import REFINE_OCCASION

REFINE_CONFIGS = (REFINE_DAILY, REFINE_OCCASION)

__all__ = ["REFINE_CONFIGS", "REFINE_DAILY", "REFINE_OCCASION"]
