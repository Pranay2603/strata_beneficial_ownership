"""Liveness and database connectivity."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import ClientDep
from app.schemas.responses import DatabaseHealth, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", status_code=status.HTTP_200_OK)
async def liveness() -> dict[str, str]:
    """Liveness only: is this process serving?

    Separate from `/api/health` on purpose, and the endpoint the hosting
    platform is pointed at. A platform health check that fails when the
    *database* is down would restart the container in a loop, which is the
    opposite of what the graceful-degradation design is for — the process is
    healthy, its dependency is not, and it should stay up saying so.
    """
    return {"status": "alive"}


@router.get("/health", response_model=HealthResponse)
async def health(client: ClientDep, response: Response) -> HealthResponse:
    """Report whether the graph database is reachable.

    Returns 200 when connected and 503 when not, so a platform health check can
    distinguish the two. The endpoint itself always answers — the process stays
    up when the database is down, which is what lets the frontend render a
    specific 'database unreachable' state instead of failing to load at all.
    """
    connected, error = await client.verify()
    if not connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if connected else "degraded",
        database=DatabaseHealth(connected=connected, error=error),
    )
