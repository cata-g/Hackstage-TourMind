from . import approvals, auth, copilot, events, fan, ingest, media, memory, planner, radar, reports, rider

ALL_ROUTERS = [m.router for m in (auth, fan, media, memory, ingest, reports, rider, copilot, radar, approvals, planner, events)]
