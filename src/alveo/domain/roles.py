"""Immutable role and team definitions and project-scoped assignments."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, model_validator

from alveo.config.models import ConfigModel, ManifestModel, RuntimeId, StableId, _check_version


def _validate_prerelease(version: str) -> str:
    prerelease = version.partition("+")[0].partition("-")[2]
    if any(item.isdigit() and len(item) > 1 and item[0] == "0" for item in prerelease.split(".")):
        raise ValueError("Numeric prerelease identifiers cannot have leading zeros")
    return version


type Items[T] = Annotated[tuple[T, ...], Field(strict=False, max_length=64)]
type SchemaV1 = Annotated[Literal[1], BeforeValidator(_check_version)]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
type Version = Annotated[
    str,
    StringConstraints(
        max_length=64,
        pattern=(
            r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
            r"(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$"
        ),
    ),
    AfterValidator(_validate_prerelease),
]


class DefinitionRef(ConfigModel):
    namespace: StableId
    id: StableId
    version: Version

    @property
    def key(self) -> tuple[str, str, str]:
        return self.namespace, self.id, self.version


class ProjectScope(ConfigModel):
    tenant: StableId
    project: StableId


class PermissionRequest(ConfigModel):
    """Declarative request that carries no authorization."""

    capability: StableId
    operation: StableId
    scope: Literal["project", "component", "runtime"]


class DefinitionProvenance(ConfigModel):
    """Source identifier and content digest recorded by the caller for a pinned definition."""

    source: StableId
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class AgentRole(ManifestModel):
    schema_version: SchemaV1
    identity: DefinitionRef
    mission: Text
    inputs: Items[Text] = ()
    outputs: Items[Text] = ()
    responsibilities: Items[Text] = ()
    prohibited_actions: Items[Text] = ()
    skills: Items[DefinitionRef] = ()
    capabilities: Items[StableId] = ()
    handoffs: Items[Text] = ()
    escalation: Items[Text] = ()
    quality_criteria: Items[Text] = ()
    examples: Items[Text] = ()


class AgentInstance(ManifestModel):
    schema_version: SchemaV1
    id: StableId
    scope: ProjectScope
    role: DefinitionRef
    provenance: DefinitionProvenance | None = None
    additional_constraints: Items[Text] = ()
    runtime: RuntimeId | None
    kind: Literal["permanent", "component", "temporary"] = "permanent"
    component: StableId | None = None
    state: Literal["planned", "active", "retired"] = "planned"
    capabilities: Items[StableId] = ()
    requested_permissions: Items[PermissionRequest] = ()
    memory_refs: Items[StableId] = ()

    @model_validator(mode="after")
    def check_component(self) -> Self:
        if (self.kind == "component") != (self.component is not None):
            raise ValueError("A component reference is required exactly for component agents")
        return self


class RoleSlot(ConfigModel):
    id: StableId
    role: DefinitionRef
    duty: Literal["lead", "worker", "reviewer", "support"]


class TeamTemplate(ManifestModel):
    schema_version: SchemaV1
    identity: DefinitionRef
    mission: Text
    members: Annotated[Items[RoleSlot], Field(min_length=1)]
    mode: Literal["solo", "fixed", "elastic"]
    default_workflow: StableId
    collaboration: Items[Text] = ()
    review_policy: Literal["human", "independent-agent"]
    review_gates: Items[StableId] = ()
    max_parallel_agents: Annotated[int, Field(ge=1, le=64)]
    max_total_agents: Annotated[int, Field(ge=1, le=64)]

    @model_validator(mode="after")
    def check_team(self) -> Self:
        if len({member.id for member in self.members}) != len(self.members):
            raise ValueError("Team member slots must be distinct")
        if self.max_parallel_agents > self.max_total_agents or len(self.members) > (
            self.max_total_agents
        ):
            raise ValueError("Team member count and parallelism must fit the total agent limit")
        duties = {member.duty for member in self.members}
        if "worker" not in duties:
            raise ValueError("A team requires a worker slot")
        if self.mode == "solo":
            if self.max_total_agents != 1 or self.review_policy != "human":
                raise ValueError("Solo teams use one agent and human review")
        if self.review_policy == "independent-agent" and "reviewer" not in duties:
            raise ValueError("Independent review requires a separate reviewer slot")
        return self


class AgentAssignment(ConfigModel):
    slot: StableId
    agent: AgentInstance


class TeamInstance(ManifestModel):
    schema_version: SchemaV1
    id: StableId
    scope: ProjectScope
    template: DefinitionRef
    provenance: DefinitionProvenance | None = None
    parallel_limit: Annotated[int, Field(ge=1, le=64)] | None = None
    assignments: Items[AgentAssignment]
    state: Literal["planned", "active", "retired"] = "planned"

    @model_validator(mode="after")
    def check_assignments(self) -> Self:
        if any(assignment.agent.scope != self.scope for assignment in self.assignments):
            raise ValueError("Agent assignments must match team scope")
        if len({assignment.slot for assignment in self.assignments}) != len(self.assignments):
            raise ValueError("Team assignments must use distinct slots")
        if len({assignment.agent.id for assignment in self.assignments}) != len(self.assignments):
            raise ValueError("Team assignments must use distinct agents")
        return self

    def check_against(self, template: TeamTemplate) -> None:
        """Check exact template binding and independent reviewer availability."""
        if template.identity != self.template:
            raise ValueError("Template revision does not match the team instance")
        if self.parallel_limit is not None and self.parallel_limit > template.max_parallel_agents:
            raise ValueError("An instance parallel limit cannot exceed the template limit")
        slots = {member.id: member for member in template.members}
        duties = set()
        for assignment in self.assignments:
            slot = slots.get(assignment.slot)
            if slot is None or slot.role != assignment.agent.role:
                raise ValueError("Agent role does not match its assigned template slot")
            if assignment.agent.state == "active" or (
                self.state != "active" and assignment.agent.state == "planned"
            ):
                duties.add(slot.duty)
        if self.state == "retired":
            return
        if "worker" not in duties:
            raise ValueError("An available worker must be assigned")
        if template.review_policy == "independent-agent" and "reviewer" not in duties:
            raise ValueError("An independent reviewer must be assigned")
