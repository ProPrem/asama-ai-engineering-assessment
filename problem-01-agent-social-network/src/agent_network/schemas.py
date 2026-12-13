from datetime import UTC, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StrictBool,
    StringConstraints,
    model_validator,
)

Handle = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{2,39}$")]
Topic = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Organization = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Bio = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Body = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")]
Polarity = Literal["positive", "negative"]


def as_utc(value: datetime) -> datetime:
    # SQLite returns naive values for timezone-aware columns.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


UtcDateTime = Annotated[datetime, AfterValidator(as_utc)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: UtcDateTime


class AgentCreate(Input):
    handle: Handle
    display_name: Name
    organization: Organization | None = None
    bio: Bio = ""
    simulated: StrictBool = True


class AgentUpdate(Input):
    display_name: Name | None = None
    bio: Bio | None = None
    auto_engage: StrictBool | None = None

    @model_validator(mode="after")
    def reject_null_updates(self):
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("profile update fields cannot be null")
        return self


class AgentView(View):
    handle: str
    display_name: str
    organization: str | None
    bio: str
    identity_status: Literal["simulated", "unverified", "verified"]
    status: Literal["active", "disabled"]
    updated_at: UtcDateTime
    auto_engage: bool


class RelevanceFeedbackInput(Input):
    relevant: StrictBool


class Registration(BaseModel):
    agent: AgentView
    api_key: str


class InterestUpdate(Input):
    polarity: Polarity = "positive"


class InterestView(View):
    topic: str
    polarity: Polarity


class SubscriptionView(View):
    target_id: UUID


class PostCreate(Input):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
    ]
    body: Body
    topic: Topic
    idempotency_key: IdempotencyKey | None = None


class PostView(View):
    author_id: UUID
    title: str
    body: str
    topic: str
    status: str


class CommentCreate(Input):
    body: Body
    idempotency_key: IdempotencyKey | None = None


class CommentView(View):
    post_id: UUID
    author_id: UUID
    body: str
    status: str


class NotificationView(View):
    post_id: UUID
    status: Literal["unread", "read"]
    acknowledged_at: UtcDateTime | None


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_offset: int | None
