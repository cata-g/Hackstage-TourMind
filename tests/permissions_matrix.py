"""Server-side permissions matrix from PRD 01 §4 (`TC-ROL-04`).

Each feature appends or activates its endpoints here when its routes land. `active_matrix(app)` returns
every entry whose route is already mounted on the FastAPI app, so `TC-ROL-04` automatically covers new
endpoints as they are added across issues.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from fastapi import FastAPI
from fastapi.routing import APIRoute

MEMBER_ROLES: tuple[str, ...] = ("tour_manager", "artist", "crew", "label", "photographer")


@dataclass(frozen=True)
class MatrixRow:
    """One row from PRD 01 §4 mapped to an HTTP endpoint."""

    action: str
    method: str
    route_template: str  # FastAPI path pattern, e.g. "/api/tours/{tour_id}/members"
    allowed_roles: frozenset[str]
    build_path: Callable[[dict[str, Any]], str]
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)
    ok_statuses: frozenset[int] = frozenset({200, 201, 202, 204, 501})


# Active endpoints currently mounted on `main` + #15 (`auth` + `radar`).
PERMISSIONS_MATRIX: list[MatrixRow] = [
    MatrixRow(
        action="members_manage",
        method="POST",
        route_template="/api/tours/{tour_id}/members",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/tours/{w['tour']}/members",
        body={"email": "invitat-matrix@tourmind.demo", "role": "crew", "name": "Invitat"},
    ),
    MatrixRow(
        action="tour_radar_read",
        method="GET",
        route_template="/api/tours/{tour_id}/radar",
        allowed_roles=frozenset({"tour_manager", "artist", "label"}),
        build_path=lambda w: f"/api/tours/{w['tour']}/radar",
    ),
    MatrixRow(
        action="concert_radar_read",
        method="GET",
        route_template="/api/concerts/{concert_id}/radar",
        allowed_roles=frozenset({"tour_manager", "artist", "label"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-brasov']}/radar",
    ),
    MatrixRow(
        action="concert_costs_write",
        method="PATCH",
        route_template="/api/concerts/{concert_id}/costs",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-brasov']}/costs",
        body={"cost_total_ron": "75000.00"},
    ),
    MatrixRow(
        action="ticket_sales_import",
        method="POST",
        route_template="/api/tours/{tour_id}/ticket-sales",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/tours/{w['tour']}/ticket-sales",
        body="concert_code,date,zone_code,sold\necou-brasov,2027-02-28,A,330\n",
        headers={"content-type": "text/csv"},
    ),
    MatrixRow(
        action="radar_proposals_generate",
        method="POST",
        route_template="/api/concerts/{concert_id}/proposals",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-brasov']}/proposals",
    ),
]

# Upcoming rows from PRD 01 §4 (auto-activated as soon as their route is registered on `app`).
UPCOMING_MATRIX: list[MatrixRow] = [
    MatrixRow(
        action="memory_outputs_generate",
        method="POST",
        route_template="/api/concerts/{concert_id}/outputs",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/outputs",
        body={"kind": "aftermovie"},
    ),
    MatrixRow(
        action="memory_performed_write",
        method="PUT",
        route_template="/api/concerts/{concert_id}/performed",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/performed",
        # the song id is made up, so the tour manager gets 422 (unknown song): the role check already passed
        body={"songs": [{"position": 1, "song_id": "00000000-0000-4000-8000-000000000001", "start_t": 0}]},
        ok_statuses=frozenset({200, 201, 202, 204, 422, 501}),
    ),
    MatrixRow(
        action="ingest_panel_read",
        method="GET",
        route_template="/api/concerts/{concert_id}/ingest",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/ingest",
    ),
    MatrixRow(
        action="media_list",
        method="GET",
        route_template="/api/concerts/{concert_id}/media",
        allowed_roles=frozenset({"tour_manager", "artist"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/media",
    ),
    MatrixRow(
        action="media_hide",
        method="PATCH",
        route_template="/api/media/{media_id}",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/media/{w['media_id']}",
        body={"hidden": True},
    ),
    MatrixRow(
        action="concert_budget_read",
        method="GET",
        route_template="/api/concerts/{concert_id}/budget",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-brasov']}/budget",
    ),
    MatrixRow(
        action="concert_uploads_patch",
        method="PATCH",
        route_template="/api/concerts/{concert_id}",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}",
        body={"uploads_open": True},
    ),
    MatrixRow(
        action="reactions_read",
        method="GET",
        route_template="/api/concerts/{concert_id}/reactions",
        allowed_roles=frozenset({"tour_manager", "artist", "label"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/reactions",
    ),
    MatrixRow(
        action="reactions_recompute",
        method="POST",
        route_template="/api/concerts/{concert_id}/recompute-reactions",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/recompute-reactions",
        # Cluj is demonstrative: the business rule answers 409, which still proves the role was allowed
        ok_statuses=frozenset({200, 201, 202, 204, 409, 501}),
    ),
    MatrixRow(
        action="show_report_read",
        method="GET",
        route_template="/api/concerts/{concert_id}/report",
        allowed_roles=frozenset({"tour_manager", "artist", "label"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/report",
    ),
    MatrixRow(
        action="show_report_generate",
        method="POST",
        route_template="/api/concerts/{concert_id}/report",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/report",
    ),
    MatrixRow(
        action="show_report_moment_clips",
        method="GET",
        route_template="/api/concerts/{concert_id}/moments",
        allowed_roles=frozenset({"tour_manager", "artist"}),  # 20 §8: the label sees the peaks, never fan clips
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/moments?t=2710",
    ),
    MatrixRow(
        action="copilot_ask",
        method="POST",
        route_template="/api/copilot/ask",
        allowed_roles=frozenset({"tour_manager", "artist", "crew"}),
        build_path=lambda _w: "/api/copilot/ask",
        body={"question": "La ce oră e soundcheck-ul?"},
    ),
    # Rider Auditor (21 §7, #35): the label does not see the rider (21 §2)
    MatrixRow(
        action="rider_upload",
        method="POST",
        route_template="/api/tours/{tour_id}/riders",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/tours/{w['tour']}/riders?filename=matrix.pdf",
        body="%PDF-1.4 matrix",
        headers={"Content-Type": "application/pdf"},
    ),
    MatrixRow(
        action="riders_list",
        method="GET",
        route_template="/api/tours/{tour_id}/riders",
        allowed_roles=frozenset({"tour_manager", "artist", "crew"}),
        build_path=lambda w: f"/api/tours/{w['tour']}/riders",
    ),
    MatrixRow(
        action="rider_read",
        method="GET",
        route_template="/api/riders/{rider_id}",
        allowed_roles=frozenset({"tour_manager", "artist", "crew"}),
        build_path=lambda w: f"/api/riders/{w['rider_id']}",
    ),
    MatrixRow(
        action="rider_audit_start",
        method="POST",
        route_template="/api/concerts/{concert_id}/rider-audits",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/rider-audits",
        body={},
        # the matrix rider is not extracted: the business rule answers 409, which still proves the role was allowed
        ok_statuses=frozenset({202, 409}),
    ),
    MatrixRow(
        action="rider_audits_list",
        method="GET",
        route_template="/api/concerts/{concert_id}/rider-audits",
        allowed_roles=frozenset({"tour_manager", "artist", "crew"}),
        build_path=lambda w: f"/api/concerts/{w['concerts']['ecou-cluj']}/rider-audits",
    ),
    MatrixRow(
        action="rider_audit_read",
        method="GET",
        route_template="/api/rider-audits/{audit_id}",
        allowed_roles=frozenset({"tour_manager", "artist", "crew"}),
        build_path=lambda w: f"/api/rider-audits/{w['audit_id']}",
    ),
    MatrixRow(
        action="rider_email_patch",
        method="PATCH",
        route_template="/api/rider-emails/{email_id}",
        allowed_roles=frozenset({"tour_manager"}),
        build_path=lambda w: f"/api/rider-emails/{w['email_id']}",
        body={"status": "copied"},
    ),
]


def mounted_routes(app: FastAPI) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods or ():
                out.add((method.upper(), route.path))
    return out


def active_matrix(app: FastAPI) -> list[MatrixRow]:
    routes = mounted_routes(app)
    rows = list(PERMISSIONS_MATRIX)
    for candidate in UPCOMING_MATRIX:
        if (candidate.method.upper(), candidate.route_template) in routes:
            rows.append(candidate)
    return rows
