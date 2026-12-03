from typing import List
from pydantic import BaseModel, Field

from .trigger import TriggerIssue


class CollectorPerf(BaseModel):
    name: str
    # type: str
    call_cnt: int
    err_cnt: int
    max_us: float
    mean_us: float
    min_us: float
    variance: float
    # metrics_collected: int
    # avg_collection_time: float
    # errors: int
    # last_error: Optional[str] = None


class WriterPerf(BaseModel):
    name: str
    call_cnt: int
    err_cnt: int
    max_us: float
    mean_us: float
    min_us: float
    variance: float
    # metrics_written: int
    # avg_write_time: float
    # buffer_size: int
    # errors: int


class WriterInfo(BaseModel):
    name: str
    type: str
    config_name: str
    series_count: int
    job_count: int
    invalid_samples: int


class ServiceMetrics(BaseModel):
    service_id: str
    service_name: str
    collectors: List[CollectorPerf] | None
    writers: List[WriterPerf] | None
    errors: dict[str, TriggerIssue] = Field(default_factory=dict)


class PrometheusMetrics(BaseModel):
    content: str
