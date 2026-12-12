"""Closet pages: uploads, tiles, filters, items and photos (EPIC-1; frontend-components 2)."""

from __future__ import annotations

import hashlib
import uuid
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from closetcast.api.deps import ContainerDep
from closetcast.api.routes.closet import ClosetQuery, read_upload
from closetcast.container import AppContainer
from closetcast.domain.closet import label
from closetcast.domain.errors import CATALOG, FieldProblem
from closetcast.domain.models import (
    BatchStatus,
    Category,
    ClosetItem,
    Color,
    ItemTags,
    Pattern,
    PhotoStatus,
    RejectedFile,
    Season,
)
from closetcast.services.closet import MAX_BATCH_FILES
from closetcast.web.forms import form_values, problems_of
from closetcast.web.routes.pages import JOB_POLL_SECONDS, ensure_ai_allowed
from closetcast.web.templating import Alert, PageContext, render

RecordId = Annotated[int, Path(gt=0, le=2**62)]

IMAGE_HEADERS = {"Cache-Control": "private, max-age=3600"}  # U2-P7; photos never change
MAX_OPEN_BATCHES = 10

TAG_FIELDS = tuple(ItemTags.model_fields)
FILTER_FIELDS = tuple(ClosetQuery.model_fields)
FILTER_LISTS = ("categories", "colors", "seasons")

NOTICES = {
    "added": "Item added to your closet.",
    "saved": "Item saved.",
    "deleted": "Item removed from your closet.",
}

CATEGORY_TABS: dict[Category, str] = {
    Category.TOP: "Tops",
    Category.BOTTOM: "Bottoms",
    Category.DRESS: "Dresses",
    Category.OUTERWEAR: "Outerwear",
    Category.SHOES: "Shoes",
    Category.ACCESSORY: "Accessories",
}

SUBCATEGORIES: dict[Category, tuple[str, ...]] = {
    Category.TOP: ("t-shirt", "shirt", "blouse", "polo", "sweater", "hoodie", "tank top"),
    Category.BOTTOM: ("jeans", "trousers", "chinos", "shorts", "skirt", "leggings"),
    Category.DRESS: ("casual dress", "cocktail dress", "evening gown", "jumpsuit"),
    Category.OUTERWEAR: ("rain jacket", "coat", "blazer", "cardigan", "puffer jacket"),
    Category.SHOES: ("sneakers", "boots", "loafers", "dress shoes", "heels", "sandals"),
    Category.ACCESSORY: ("scarf", "hat", "belt", "bag", "tie", "gloves"),
}


def _invalid(fields: list[FieldProblem]) -> Alert:
    return Alert(
        message=CATALOG["VALIDATION_ERROR"].message,
        code="VALIDATION_ERROR",
        fields=tuple((f.field.replace("_", " "), f.problem) for f in fields),
    )


def tiles_context(batch: BatchStatus) -> dict[str, Any]:
    """Poll address with what the page already shows, so an unchanged list is not sent again."""
    seen = hashlib.sha256(batch.model_dump_json().encode()).hexdigest()[:16]
    done = sum(tile.status is not PhotoStatus.PENDING for tile in batch.tiles)
    query = urlencode({"seen": seen, "done": done})
    return {
        "batch": batch,
        "seen": seen,
        "done": done,
        "poll_url": None if batch.finished else f"/closet/batches/{batch.batch_id}?{query}",
        "poll_seconds": JOB_POLL_SECONDS,
    }


def build_closet_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    def closet_page(
        request: Request,
        container: AppContainer,
        *,
        values: dict[str, Any] | None = None,
        rejected: tuple[RejectedFile, ...] = (),
        shown_batch: str | None = None,
        notice: str | None = None,
    ) -> HTMLResponse:
        values = values or {}
        alerts, status = [], 200
        try:
            query = ClosetQuery.model_validate(values)
        except ValidationError as exc:
            alerts, status = [_invalid(problems_of(exc))], 422
            query = ClosetQuery()
        found = container.closet.page(query.filters, query.page)
        filters = {k: v for k, v in values.items() if v and k != "page"}
        batches = container.closet.open_batches()[:MAX_OPEN_BATCHES]
        if shown_batch is not None and all(b.batch_id != shown_batch for b in batches):
            batches.insert(0, container.closet.batch_status(shown_batch))

        def page_url(number: int) -> str:
            return "/closet?" + urlencode({**filters, "page": number}, doseq=True)

        others = {k: v for k, v in filters.items() if k != "categories"}
        chosen = values.get("categories") or []

        def category_tab(key: str, text: str) -> dict[str, Any]:
            query = others | ({"categories": key} if key != "all" else {})
            return {
                "key": key,
                "text": text,
                "url": "/closet" + ("?" + urlencode(query, doseq=True) if query else ""),
                "current": key in chosen or (key == "all" and not chosen),
            }

        context = PageContext(
            "Closet",
            "closet",
            alerts=alerts,
            extra={
                "upload_code": uuid.uuid4().hex,
                "max_files": MAX_BATCH_FILES,
                "notice_accepted": container.privacy.is_acknowledged(),
                "batches": [tiles_context(b) for b in batches],
                "rejected": [(r, CATALOG[r.code].message) for r in rejected],
                "category_tabs": [
                    category_tab("all", "All"),
                    *(category_tab(c.value, CATEGORY_TABS[c]) for c in Category),
                ],
                "narrowed": bool(others),
                "colors": list(Color),
                "values": values,
                "filtered": bool(filters),
                "found": found,
                "grid_url": page_url(found.page),
                "previous_url": page_url(found.page - 1) if found.page > 1 else None,
                "next_url": page_url(found.page + 1) if found.page < found.pages else None,
                "closet_empty": container.closet.is_empty(),
                "notice": NOTICES.get(notice or ""),
            },
        )
        return render(templates, container, request, "closet/index.html", context, status)

    def item_form(
        request: Request,
        container: AppContainer,
        item: ClosetItem | None,
        values: dict[str, Any],
        problems: list[FieldProblem] | None = None,
    ) -> HTMLResponse:
        context = PageContext(
            "Edit item" if item else "Add an item",
            "closet",
            alerts=[_invalid(problems)] if problems else [],
            extra={
                "item": item,
                "values": values,
                "errors": {p.field: p.problem for p in problems or []},
                "category_options": [(c.value, label(c.value)) for c in Category],
                "color_options": [(c.value, label(c.value)) for c in Color],
                "pattern_options": [(p.value, label(p.value)) for p in Pattern],
                "seasons": list(Season),
                "subcategories": SUBCATEGORIES,
            },
        )
        status = 422 if problems else 200
        return render(templates, container, request, "closet/item.html", context, status)

    # ------------------------------------------------------------------ list and upload

    @router.get("/closet", response_class=HTMLResponse)
    def closet(
        request: Request,
        container: ContainerDep,
        notice: Annotated[str | None, Query(max_length=20)] = None,
    ) -> HTMLResponse:
        values = form_values(request.query_params, FILTER_FIELDS, lists=FILTER_LISTS)
        return closet_page(request, container, values=values, notice=notice)

    @router.get("/closet/photos")
    def after_upload() -> RedirectResponse:
        """The upload result is shown at this address; opening it again shows the closet."""
        return RedirectResponse("/closet", status_code=303)

    @router.post("/closet/photos", response_class=HTMLResponse)
    async def upload(request: Request, container: ContainerDep) -> Response:
        redirect = ensure_ai_allowed(container, request)
        if redirect is not None:
            return redirect
        try:
            code, files = await read_upload(request)
            result = await container.closet.upload_batch(code, files)
        finally:
            await request.close()  # removes the temporary copies
        return closet_page(
            request, container, rejected=result.rejected, shown_batch=result.batch_id
        )

    @router.get("/closet/batches/{batch_id}", response_class=HTMLResponse)
    def tiles(
        request: Request,
        batch_id: str,
        container: ContainerDep,
        seen: Annotated[str, Query(max_length=16)] = "",
        done: Annotated[int, Query(ge=0, le=MAX_BATCH_FILES)] = 0,
    ) -> Response:
        context = tiles_context(container.closet.batch_status(batch_id))
        if context["seen"] == seen:
            return Response(status_code=204)  # nothing new: keep the page (and focus) as it is
        response = templates.TemplateResponse(request, "closet/tiles.html", context)
        if context["done"] != done:
            response.headers["HX-Trigger"] = "closet-changed"  # refreshes the item grid once
        return response

    @router.post("/closet/photos/{photo_id}/retry")
    async def retry(request: Request, photo_id: RecordId, container: ContainerDep) -> Response:
        redirect = ensure_ai_allowed(container, request)
        if redirect is not None:
            return redirect
        container.closet.retry(photo_id)
        return RedirectResponse("/closet", status_code=303)

    @router.post("/closet/photos/{photo_id}/dismiss")
    def dismiss(photo_id: RecordId, container: ContainerDep) -> RedirectResponse:
        container.closet.dismiss(photo_id)
        return RedirectResponse("/closet", status_code=303)

    # ------------------------------------------------------------------ photos

    @router.get("/closet/photos/{photo_id}/image")
    def upload_image(photo_id: RecordId, container: ContainerDep) -> FileResponse:
        path = container.closet.upload_image(photo_id)
        return FileResponse(path, media_type="image/jpeg", headers=IMAGE_HEADERS)

    @router.get("/closet/{item_id}/image")
    def item_image(item_id: RecordId, container: ContainerDep) -> FileResponse:
        path = container.closet.item_image(item_id)
        return FileResponse(path, media_type="image/jpeg", headers=IMAGE_HEADERS)

    # ------------------------------------------------------------------ items

    async def submitted(
        request: Request,
    ) -> tuple[dict[str, Any], ItemTags | None, list[FieldProblem]]:
        values = form_values(await request.form(), TAG_FIELDS, lists=("seasons",))
        try:
            tags = ItemTags.model_validate({"rain_suitable": False} | values)
        except ValidationError as exc:
            return values, None, problems_of(exc)
        return values, tags, []

    @router.get("/closet/new", response_class=HTMLResponse)
    def new_item(request: Request, container: ContainerDep) -> HTMLResponse:
        return item_form(request, container, None, {"seasons": [s.value for s in Season]})

    @router.post("/closet/new", response_class=HTMLResponse)
    async def add_item(request: Request, container: ContainerDep) -> Response:
        values, tags, problems = await submitted(request)
        if tags is None:
            return item_form(request, container, None, values, problems)
        container.closet.add_manual(tags)
        return RedirectResponse("/closet?notice=added", status_code=303)

    @router.get("/closet/{item_id}", response_class=HTMLResponse)
    def edit_item(request: Request, item_id: RecordId, container: ContainerDep) -> HTMLResponse:
        item = container.closet.get_item(item_id)
        return item_form(request, container, item, item.model_dump(mode="json"))

    @router.post("/closet/{item_id}", response_class=HTMLResponse)
    async def save_item(request: Request, item_id: RecordId, container: ContainerDep) -> Response:
        item = container.closet.get_item(item_id)
        values, tags, problems = await submitted(request)
        if tags is None:
            return item_form(request, container, item, values, problems)
        container.closet.update_tags(item_id, tags)
        return RedirectResponse("/closet?notice=saved", status_code=303)

    @router.post("/closet/{item_id}/confirm")
    def confirm_item(item_id: RecordId, container: ContainerDep) -> RedirectResponse:
        container.closet.confirm_tags(item_id)
        return RedirectResponse("/closet?notice=saved", status_code=303)

    @router.get("/closet/{item_id}/delete", response_class=HTMLResponse)
    def ask_delete(request: Request, item_id: RecordId, container: ContainerDep) -> HTMLResponse:
        context = PageContext(
            "Remove item", "closet", extra={"item": container.closet.get_item(item_id)}
        )
        return render(templates, container, request, "closet/delete.html", context)

    @router.post("/closet/{item_id}/delete")
    def delete_item(item_id: RecordId, container: ContainerDep) -> RedirectResponse:
        container.closet.delete_item(item_id)
        return RedirectResponse("/closet?notice=deleted", status_code=303)

    return router
