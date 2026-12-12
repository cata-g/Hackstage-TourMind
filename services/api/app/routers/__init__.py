from . import approvals, auth, copilot, events, fan, media, memory, planner, radar, reports, rider

ALL_ROUTERS = [m.router for m in (auth, fan, media, memory, reports, rider, copilot, radar, approvals, planner, events)]
