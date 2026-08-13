"""Shared FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.db.driver import GraphClient


def get_graph_client(request: Request) -> GraphClient:
    """The process-wide client, created during application startup.

    Held on ``app.state`` rather than in a module global so tests can build an
    app with a substitute client.
    """
    return request.app.state.graph_client


ClientDep = Annotated[GraphClient, Depends(get_graph_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
