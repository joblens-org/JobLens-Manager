from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .trigger import TriggerIssue


def nonzero_uint64(value: str) -> str:
    if int(value) > 2**64 - 1:
        raise ValueError('JobID must fit uint64')
    return value


JobID = Annotated[str, StringConstraints(pattern=r'^[1-9][0-9]{0,19}$'), AfterValidator(nonzero_uint64)]
PositivePID = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]
CollectorName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Namespace = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CondorFacts(BaseModel):
    model_config = ConfigDict(extra='forbid')

    cluster_id: int = Field(strict=True, gt=0, le=2**53 - 1)
    proc_id: int = Field(strict=True, ge=0, le=2**53 - 1)
    starter_pid: PositivePID | None = None
    slots_cgroup_path: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r'^/')] | None = None


class JobCreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    service_id: str
    type: Literal['job.condor', 'job.common']
    JobPIDs: list[PositivePID] = Field(min_length=1)
    Lens: list[CollectorName] = Field(min_length=1)
    clusterName: Namespace | None = None
    clusterTag: Namespace | None = None
    sub_attr: CondorFacts | None = None

    @model_validator(mode='after')
    def check_namespace_and_facts(self):
        if self.type == 'job.condor' and (
            self.sub_attr is None or self.clusterName is None or self.clusterTag is None
        ):
            raise ValueError('Condor requires clusterName, clusterTag and sub_attr.cluster_id/proc_id')
        return self


class JobPIDIdentity(BaseModel):
    pid: int
    start_ticks: int
    boot_id: str


class JobInfo(BaseModel):
    JobID: JobID
    JobNativeID: str
    scheduler_type: str
    clusterName: str
    clusterTag: str
    step_id: str
    schema_version: int
    revision: int
    state: Literal['active', 'closing']
    source: str
    identity_complete: bool
    mode: str
    desired_collectors: list[str]
    pid_identities: list[JobPIDIdentity]
    attributes: dict | None = None


class JobPage(BaseModel):
    status: Literal['ok']
    snapshot_revision: int
    records: list[JobInfo]
    next_cursor: str | None


class JobListResponse(BaseModel):
    service_id: str
    service_name: str
    jobs: list[JobInfo] | None = None
    error: TriggerIssue | None = None


class JobCreated(BaseModel):
    status: Literal['success']
    JobID: JobID


class JobCount(BaseModel):
    job_count: int
    status: Literal['ok']


class JobErased(BaseModel):
    status: Literal['success']
    mode: Literal['erase']
    deleted_count: int
    erased_instances: list[JobID]
    record_retained: Literal[False]


class JobStopped(BaseModel):
    status: Literal['success']
    mode: Literal['stop']
    stopped_count: int
    stopped_instances: list[JobID]
    apply_errors: list[dict]
    record_retained: Literal[True]


class CollectionUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    collectors: list[CollectorName]
    expected_revision: int | None = Field(default=None, ge=0, le=2**53 - 1)


class CollectionSelection(BaseModel):
    JobID: JobID
    revision: int
    mode: str
    desired_collectors: list[str]
    applied_collectors: list[str]
    draining: bool
    errors: list[dict]


class CollectionCommand(BaseModel):
    status: Literal['accepted']
    targets: list[CollectionSelection]
