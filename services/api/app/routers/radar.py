"""Tour Radar: sales, break-even, proposals (PRD 23, #43-#45)."""
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from tourmind_common.jobs import aenqueue

from .. import storage
from ..radar import calc, sales_csv, service
from ..radar.access import Conn, CurrentUser, concert_access, tour_access

router = APIRouter(tags=["radar"])

TOUR_MANAGER = frozenset({"tour_manager"})


def _today(request: Request):
    return request.app.state.settings.today()


def _presign(request: Request):
    settings = request.app.state.settings
    return lambda key: storage.presign_get("renders", key, settings=settings)


def _view(access, data: dict) -> dict:
    return data if access.sees_costs else calc.strip_costs(data)


_CSV_BODY = {"requestBody": {"required": True, "content": {"text/csv": {"schema": {
    "type": "string", "description": "concert_code,date,zone_code,sold (02 §5.3)"}}}}}


@router.post("/tours/{tour_id}/ticket-sales", openapi_extra=_CSV_BODY)
async def import_ticket_sales(tour_id: UUID, request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    """Imports the daily ticket sales CSV (upsert on concert, date, zone), then queues `radar_recompute`."""
    await tour_access(conn, tour_id, user_id, TOUR_MANAGER)
    try:
        csv_text = (await request.body()).decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(422, detail=[{"line": 0, "msg": "fișierul trebuie să fie UTF-8"}])
    try:
        rows = sales_csv.parse(csv_text)
        async with conn.transaction():
            result = await sales_csv.upsert(conn, str(tour_id), rows)
            job_id = await aenqueue(conn, "radar_recompute", {"tour_id": str(tour_id), "reason": "ticket_sales_csv"})
    except sales_csv.CsvError as exc:
        raise HTTPException(422, detail=exc.errors)
    return {**result, "job_id": job_id}


@router.get("/tours/{tour_id}/radar")
async def get_tour_radar(tour_id: UUID, request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    """The tour map: every concert with status, reaction, pace, projection; break-even for the tour manager."""
    access = await tour_access(conn, tour_id, user_id)
    return _view(access, await service.tour_radar(conn, tour_id, _today(request)))


@router.get("/concerts/{concert_id}/radar")
async def get_concert_radar(concert_id: UUID, request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    """The city panel: sales by day and zone, current proposals; costs and break-even for the tour manager."""
    access = await concert_access(conn, concert_id, user_id)
    return _view(access, await service.concert_radar(conn, concert_id, _today(request), _presign(request)))


class CostsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cost_total_ron: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    ticket_price_ron: Decimal | None = Field(None, gt=0, max_digits=12, decimal_places=2)
    fees_pct: Decimal | None = Field(None, ge=0, lt=1, max_digits=5, decimal_places=4)


@router.patch("/concerts/{concert_id}/costs")
async def patch_concert_costs(concert_id: UUID, body: CostsPatch, request: Request, conn=Conn,
                              user_id: UUID = CurrentUser) -> dict:
    """Manual costs. Only the fields sent change; `cost_total_ron: null` clears the cost."""
    await concert_access(conn, concert_id, user_id, TOUR_MANAGER)
    fields = body.model_fields_set
    if not fields:
        raise HTTPException(422, detail="trimite cel puțin unul dintre cost_total_ron, ticket_price_ron, fees_pct")
    if "ticket_price_ron" in fields and body.ticket_price_ron is None:
        raise HTTPException(422, detail="ticket_price_ron nu poate fi gol")
    if "fees_pct" in fields and body.fees_pct is None:
        raise HTTPException(422, detail="fees_pct nu poate fi gol")
    sets, params = [], []
    for name in ("cost_total_ron", "ticket_price_ron", "fees_pct"):
        if name in fields:
            sets.append(f"{name} = %s")
            params.append(getattr(body, name))
    if "cost_total_ron" in fields:
        sets.append("cost_source = %s")
        params.append(None if body.cost_total_ron is None else "manual")
    await conn.execute(f"UPDATE concerts SET {', '.join(sets)} WHERE id = %s", (*params, concert_id))
    return await service.concert_radar(conn, concert_id, _today(request), _presign(request))


@router.post("/concerts/{concert_id}/proposals", status_code=202)
async def create_proposals(concert_id: UUID, request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    """Starts the `radar_proposals` graph (setlist + post); the proposals land in `approvals` (23 §10)."""
    await concert_access(conn, concert_id, user_id, TOUR_MANAGER)
    payload = {"concert_id": str(concert_id), "trigger": "manual", "today": _today(request).isoformat(),
               "requested_by": str(user_id)}
    async with conn.transaction():
        job_id = await aenqueue(conn, "radar_proposals", payload, concert_id=concert_id)
    return {"job_id": job_id}
