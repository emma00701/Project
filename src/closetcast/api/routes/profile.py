"""``/api/profile``: the style profile as JSON (US-2.1)."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from closetcast.api.deps import ContainerDep
from closetcast.domain.models import ProfileInput, StyleProfile

router = APIRouter(prefix="/api/profile")


class ProfileSavedOut(BaseModel):
    profile: StyleProfile
    city_checked: bool


@router.get("", response_model=StyleProfile)
def get_profile(container: ContainerDep) -> StyleProfile:
    return container.profile.get()


@router.put("", response_model=ProfileSavedOut)
async def save_profile(data: ProfileInput, container: ContainerDep) -> ProfileSavedOut:
    saved = await container.profile.save(data)
    return ProfileSavedOut(profile=saved.profile, city_checked=saved.city_checked)
