"""KerbIQ FastAPI application entrypoint."""

from __future__ import annotations

from kerbiq.api.app import create_app

app = create_app()

__all__ = ["app", "create_app"]
