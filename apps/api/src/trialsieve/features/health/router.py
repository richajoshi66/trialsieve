"""``GET /health``: is the process up, and which version is it."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from trialsieve import __version__

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health")
def health() -> Health:
    return Health(status="ok", version=__version__)
