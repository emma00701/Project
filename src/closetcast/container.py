"""Application container (LC22): builds every component once, with test overrides.

Later units add their repositories, tools, use cases, job handlers and services here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from closetcast.agent.engine import AgentEngine
from closetcast.agent.llm import LLMClient, OpenAILLMClient
from closetcast.agent.prompts.u3 import U3_USE_CASES
from closetcast.agent.tools_registry import ToolRegistry
from closetcast.agent.usecases import UseCaseRegistry
from closetcast.config import Settings
from closetcast.db.cache import CacheRepository
from closetcast.db.closet import ClosetRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.photos import PhotoFiles, PhotoRepository
from closetcast.db.plans import PlanRepository
from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.db.worn_log import WornLog
from closetcast.domain.clock import Clock, RandomSource, SystemClock, SystemRandom
from closetcast.domain.models import ClosetFilters, JobType
from closetcast.jobs.runner import JobRunner
from closetcast.knowledge.loader import Knowledge, load_knowledge
from closetcast.security.middleware import BodyLimits
from closetcast.services.ai_status import AIStatusService
from closetcast.services.closet import ClosetService
from closetcast.services.closet_cleanup import ClosetCleanup
from closetcast.services.context_builder import ContextBuilder
from closetcast.services.daily import DailyOutfitService
from closetcast.services.deadline import Deadline
from closetcast.services.gaps import GapService
from closetcast.services.health import HealthService
from closetcast.services.occasion import OccasionService
from closetcast.services.plan_sources import PlanSources
from closetcast.services.privacy import PrivacyService
from closetcast.services.profile import ProfileService
from closetcast.services.refinement import RefinementService
from closetcast.services.tagging import TaggingService, TagPhotoPayload
from closetcast.services.u3_context import U3Context
from closetcast.tools.closet_search import (
    SEARCH_CLOSET_DESCRIPTION,
    ClosetSearch,
    make_closet_search_tool,
)
from closetcast.tools.dress_codes import TOOL_DESCRIPTION as DRESS_CODE_DESCRIPTION
from closetcast.tools.dress_codes import TOOL_NAME as DRESS_CODE_TOOL
from closetcast.tools.dress_codes import DressCodeArgs, make_dress_code_tool
from closetcast.tools.geocoding import Geocoder
from closetcast.tools.http import MinIntervalLimiter, Sleep, create_http_client
from closetcast.tools.parsing import EventParser
from closetcast.tools.places import NOMINATIM_INTERVAL_S, PlaceArgs, PlaceLookup, make_place_tool
from closetcast.tools.places import TOOL_DESCRIPTION as PLACE_DESCRIPTION
from closetcast.tools.places import TOOL_NAME as PLACE_TOOL
from closetcast.tools.style_profile import (
    GET_STYLE_PROFILE_DESCRIPTION,
    GetStyleProfileArgs,
    StyleProfileReader,
    make_style_profile_tool,
)
from closetcast.tools.weather import (
    GET_WEATHER_DESCRIPTION,
    GetWeatherArgs,
    WeatherService,
    make_weather_tool,
)


@dataclass
class Overrides:
    """Test seams (nfr-design-patterns 6). Anything left as None uses the real thing."""

    clock: Clock | None = None
    rng: RandomSource | None = None
    llm: LLMClient | None = None
    http_transport: httpx.AsyncBaseTransport | None = None
    sleep: Sleep | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class AppContainer:
    settings: Settings
    clock: Clock
    rng: RandomSource
    db: Database
    cache: CacheRepository
    jobs: JobRepository
    profiles: ProfileRepository
    http: httpx.AsyncClient
    ai_status: AIStatusService
    llm: LLMClient
    tools: ToolRegistry
    use_cases: UseCaseRegistry
    engine: AgentEngine
    geocoder: Geocoder
    weather: WeatherService
    context_builder: ContextBuilder
    privacy: PrivacyService
    deadline: Deadline
    runner: JobRunner
    health: HealthService
    body_limits: BodyLimits
    # U2
    plans: PlanSources  # U3 and U4 register their saved plans here
    closet: ClosetService
    closet_search: ClosetSearch
    profile: ProfileService
    gaps: GapService
    closet_cleanup: ClosetCleanup
    # U3
    knowledge: Knowledge
    plan_store: PlanRepository  # registered in ``plans`` as a PlanUsage and PlanNeedsSource
    places: PlaceLookup
    daily: DailyOutfitService
    occasions: OccasionService
    refinement: RefinementService

    async def aclose(self) -> None:
        """Shutdown steps 3 and 4 (logical-components 2)."""
        await self.llm.aclose()
        await self.http.aclose()
        self.db.dispose()


def build_container(settings: Settings, overrides: Overrides | None = None) -> AppContainer:
    """Startup steps 3 to 8 (logical-components 2). The runner is started by the app."""
    o = overrides or Overrides()
    clock = o.clock or SystemClock()
    rng = o.rng or SystemRandom()

    db = Database(settings.database_path)
    db.create_tables()
    cache = CacheRepository(db, clock)
    jobs = JobRepository(db, clock)
    profiles = ProfileRepository(db, clock)
    cache.purge_expired()
    jobs.purge_finished()
    jobs.requeue_running()

    ai_status = AIStatusService(settings.llm_configured)
    http = create_http_client(settings.nominatim_contact, transport=o.http_transport)
    llm = o.llm or OpenAILLMClient(settings, ai_status)

    geocoder = Geocoder(http, cache, o.sleep)
    weather = WeatherService(http, cache, o.sleep)
    tools = ToolRegistry()
    tools.register(
        "get_weather", GetWeatherArgs, make_weather_tool(weather, clock), GET_WEATHER_DESCRIPTION
    )
    use_cases = UseCaseRegistry(known_tools=None)
    runner = JobRunner(
        jobs,
        clock,
        rng,
        {
            JobType.TAG_PHOTO: settings.job_concurrency_tag_photo,
            JobType.PLAN_TRIP: settings.job_concurrency_plan_trip,
        },
    )
    ai_status.set_resume_hook(runner.resume_blocked)
    privacy = PrivacyService(profiles)

    # U2: closet, profile and gaps
    closet_items = ClosetRepository(db, clock)
    photos = PhotoRepository(db, clock)
    photo_files = PhotoFiles(settings.data_dir / "photos")
    closet_search = ClosetSearch(closet_items, profiles, clock)
    style_profile = StyleProfileReader(profiles, closet_items)
    tools.register(
        "search_closet",
        ClosetFilters,
        make_closet_search_tool(closet_search),
        SEARCH_CLOSET_DESCRIPTION,
    )
    tools.register(
        "get_style_profile",
        GetStyleProfileArgs,
        make_style_profile_tool(style_profile),
        GET_STYLE_PROFILE_DESCRIPTION,
    )
    tagging = TaggingService(photos, photo_files, llm)
    runner.register(JobType.TAG_PHOTO, TagPhotoPayload, tagging.tag)
    plans = PlanSources()
    closet = ClosetService(
        closet_items, photos, photo_files, jobs, runner, privacy, ai_status, plans
    )
    engine = AgentEngine(llm, tools)
    context_builder = ContextBuilder(geocoder, weather, clock, closet_search, style_profile)
    deadline = Deadline(settings.ai_request_deadline_s)
    profile = ProfileService(profiles, closet_items, geocoder, clock)
    gaps = GapService(closet_items, plans, clock)

    # U3: daily, occasion and refinement (U3 logical-components 2a and 4)
    knowledge = load_knowledge()  # a broken content file stops startup (BR-DC1)
    plan_store = PlanRepository(db, clock)
    plans.add_usage(plan_store)
    plans.add_needs(plan_store)
    nominatim = MinIntervalLimiter(NOMINATIM_INTERVAL_S, clock, o.sleep or asyncio.sleep)
    places = PlaceLookup(http, cache, nominatim)  # U4 uses the same limiter
    tools.register(
        DRESS_CODE_TOOL, DressCodeArgs, make_dress_code_tool(knowledge), DRESS_CODE_DESCRIPTION
    )
    tools.register(PLACE_TOOL, PlaceArgs, make_place_tool(places), PLACE_DESCRIPTION)
    for config in U3_USE_CASES:
        use_cases.add(config)  # no agent tools (U3 business-logic-model 1)
    worn = WornLog(db)
    u3_context = U3Context(context_builder, profile, profiles, worn, privacy, ai_status, clock)
    daily = DailyOutfitService(u3_context, engine, plan_store, gaps, profile, worn, deadline, clock)
    occasions = OccasionService(
        u3_context,
        engine,
        EventParser(llm),
        places,
        knowledge,
        plan_store,
        gaps,
        deadline,
        clock,
    )
    refinement = RefinementService(u3_context, engine, plan_store, gaps, daily, deadline, clock)

    return AppContainer(
        settings=settings,
        clock=clock,
        rng=rng,
        db=db,
        cache=cache,
        jobs=jobs,
        profiles=profiles,
        http=http,
        ai_status=ai_status,
        llm=llm,
        tools=tools,
        use_cases=use_cases,
        engine=engine,
        geocoder=geocoder,
        weather=weather,
        context_builder=context_builder,
        privacy=privacy,
        deadline=deadline,
        runner=runner,
        health=HealthService(db, jobs, settings.llm_configured, lambda: runner.running),
        body_limits=BodyLimits(),
        plans=plans,
        closet=closet,
        closet_search=closet_search,
        profile=profile,
        gaps=gaps,
        closet_cleanup=ClosetCleanup(photos, photo_files, closet.enqueue_tagging, clock),
        knowledge=knowledge,
        plan_store=plan_store,
        places=places,
        daily=daily,
        occasions=occasions,
        refinement=refinement,
    )
