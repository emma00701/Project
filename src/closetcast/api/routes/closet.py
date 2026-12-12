"""``/api/closet``: uploads, tiles and items as JSON (EPIC-1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from closetcast.api.deps import ContainerDep
from closetcast.domain.errors import BatchTooLargeError, ValidationFailedError
from closetcast.domain.models import (
    BatchStatus,
    BatchUploadResult,
    Category,
    ClosetFilters,
    ClosetItem,
    Color,
    ItemSource,
    ItemTags,
    Pattern,
    SeasonSet,
)
from closetcast.services.closet import MAX_BATCH_FILES

router = APIRouter(prefix="/api/closet")

RecordId = Annotated[int, Path(gt=0, le=2**62)]


class ClosetQuery(ClosetFilters):
    page: int = Field(default=1, ge=1, le=100_000)

    @property
    def filters(self) -> ClosetFilters:
        return ClosetFilters.model_validate(self.model_dump(exclude={"page"}))


class ItemOut(BaseModel):
    id: int
    description: str
    category: Category
    subcategory: str | None
    primary_color: Color | None
    secondary_color: Color | None
    pattern: Pattern | None
    formality: int
    warmth: int
    seasons: SeasonSet
    rain_suitable: bool
    source: ItemSource
    reviewed: bool
    image_url: str | None

    @classmethod
    def of(cls, item: ClosetItem) -> ItemOut:
        fields = item.model_dump(include=set(cls.model_fields))
        image_url = f"/closet/{item.id}/image" if item.photo_ref else None
        return cls(**fields, description=item.description, image_url=image_url)


class PageOut(BaseModel):
    items: list[ItemOut]
    total: int
    page: int
    pages: int


async def read_upload(request: Request) -> tuple[str, list[UploadFile]]:
    """The upload form's one-time code and files. Call only after the privacy and AI
    checks, so nothing is read before the user agreed."""
    try:
        form = await request.form(max_files=MAX_BATCH_FILES, max_fields=10)
    except StarletteHTTPException as exc:
        if "Too many files" in str(exc.detail):
            raise BatchTooLargeError() from None
        raise ValidationFailedError() from None
    code = form.get("upload_code")
    files = [f for f in form.getlist("photos") if isinstance(f, UploadFile)]
    # A browser sends one nameless empty part when no file was chosen.
    chosen = [f for f in files if f.filename or f.size]
    return (code if isinstance(code, str) else ""), chosen


@router.get("", response_model=PageOut)
def list_items(query: Annotated[ClosetQuery, Query()], container: ContainerDep) -> PageOut:
    found = container.closet.page(query.filters, query.page)
    return PageOut(
        items=[ItemOut.of(i) for i in found.items],
        total=found.total,
        page=found.page,
        pages=found.pages,
    )


@router.post("", response_model=ItemOut, status_code=201)
def add_item(tags: ItemTags, container: ContainerDep) -> ItemOut:
    return ItemOut.of(container.closet.add_manual(tags))


@router.post("/photos", response_model=BatchUploadResult)
async def upload_photos(request: Request, container: ContainerDep) -> BatchUploadResult:
    container.closet.require_ai_allowed()
    try:
        code, files = await read_upload(request)
        return await container.closet.upload_batch(code, files)
    finally:
        await request.close()  # removes the temporary copies


@router.get("/batches/{batch_id}", response_model=BatchStatus)
def batch_status(batch_id: str, container: ContainerDep) -> BatchStatus:
    return container.closet.batch_status(batch_id)


@router.post("/photos/{photo_id}/retry", response_model=BatchStatus)
async def retry_photo(photo_id: RecordId, container: ContainerDep) -> BatchStatus:
    return container.closet.batch_status(container.closet.retry(photo_id))


@router.post("/photos/{photo_id}/dismiss", response_model=BatchStatus)
def dismiss_photo(photo_id: RecordId, container: ContainerDep) -> BatchStatus:
    return container.closet.batch_status(container.closet.dismiss(photo_id))


@router.get("/{item_id}", response_model=ItemOut)
def get_item(item_id: RecordId, container: ContainerDep) -> ItemOut:
    return ItemOut.of(container.closet.get_item(item_id))


@router.put("/{item_id}", response_model=ItemOut)
def update_item(item_id: RecordId, tags: ItemTags, container: ContainerDep) -> ItemOut:
    return ItemOut.of(container.closet.update_tags(item_id, tags))


@router.post("/{item_id}/confirm", response_model=ItemOut)
def confirm_item(item_id: RecordId, container: ContainerDep) -> ItemOut:
    return ItemOut.of(container.closet.confirm_tags(item_id))


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: RecordId, container: ContainerDep) -> None:
    container.closet.delete_item(item_id)
