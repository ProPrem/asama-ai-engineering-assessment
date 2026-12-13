import hashlib
import re
import secrets
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Agent

bearer = HTTPBearer(auto_error=False, scheme_name="Agent API key")


def digest(key: str) -> str:
    return hashlib.sha256(key.encode("ascii")).hexdigest()


def issue_key() -> tuple[str, str]:
    key = "an_" + secrets.token_urlsafe(32)
    return key, digest(key)


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[Session, Depends(get_db)]


def authenticate(
    db: Database,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Agent:
    if credentials and re.fullmatch(r"an_[A-Za-z0-9_-]{43}", credentials.credentials):
        agent = db.scalar(
            select(Agent).where(
                Agent.api_key_hash == digest(credentials.credentials),
                Agent.status == "active",
            )
        )
        if agent is not None:
            return agent
    raise HTTPException(
        401,
        "Valid agent credentials are required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


CurrentAgent = Annotated[Agent, Depends(authenticate)]
