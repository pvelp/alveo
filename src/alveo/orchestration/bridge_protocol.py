"""Portable chat views and reservations. No prompt, response or session secret in events."""

from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_protocol import HostId, ProjectId, Thread, Token


class Employee(ConfigModel):
    role: StableId
    agent: str
    chat: Thread | None = None


class Team(ConfigModel):
    action: Literal["team"]
    source: Thread
    employees: list[Employee] = Field(min_length=1, max_length=32)


class Observe(ConfigModel):
    action: Literal["observe"]
    source: Thread
    agent: str
    chat: Thread
    reply: Token


class Recover(ConfigModel):
    action: Literal["recover"]
    source: Thread
    agent: str
    chat: Thread
    confirmed_unstarted: Literal[True]


class Ask(ConfigModel):
    action: Literal["ask"]
    source: Thread
    agent: str
    text: str = Field(min_length=1, max_length=4096)


class Check(ConfigModel):
    action: Literal["check"]
    source: Thread
    agent: str


COMMAND = TypeAdapter(
    Annotated[Team | Observe | Recover | Ask | Check, Field(discriminator="action")]
)


class View(ConfigModel):
    agent: str
    role: StableId
    name: str
    thread: HostId | None
    token: Token


class TeamClaim(ConfigModel):
    binding: Digest
    project: ProjectId
    coordinator: HostId
    additions: list[View] = Field(min_length=1, max_length=32)


class ViewReceipt(ConfigModel):
    agent: str
    token: Token
    thread: HostId


class MessageClaim(ConfigModel):
    agent: str
    thread: HostId
    key: Digest
    request: Digest
    recipient: Digest
