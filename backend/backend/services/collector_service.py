from typing import Literal, TypeVar
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from backend.common.logger import logger
from backend.config import settings
from backend.models import CollectorPerf, WriterInfo, WriterPerf
from backend.models.job import (
    CollectionCommand, CollectionSelection, CollectionUpdate, JobCount, JobCreated,
    JobCreateRequest, JobErased, JobInfo, JobPage, JobStopped,
)
from backend.models.trigger import TriggerIssue

JOBS = '/joblens/v2/jobs'
T = TypeVar('T', bound=BaseModel)


class TriggerError(HTTPException):
    def __init__(self, status: int, code: str, message: str, candidates: list[str] | None = None):
        self.issue = TriggerIssue(status=status, code=code, message=message, candidates=candidates)
        super().__init__(status_code=status, detail=self.issue.model_dump(exclude_none=True))


class _CollectorPerformance(BaseModel):
    status: Literal['ok']
    collectors_perf: list[CollectorPerf]


class _CollectorEntry(BaseModel):
    name: str
    scope: str


class _CollectorStatus(BaseModel):
    status: Literal['ok']
    collectors: list[_CollectorEntry]


class _WriterPerformance(BaseModel):
    status: Literal['ok']
    writers_perf: list[WriterPerf]


class _ProcessHealth(BaseModel):
    healthy: bool


class _DiscoverySource(BaseModel):
    name: str
    started: bool
    start_note: str


class JobLensStatus(BaseModel):
    model_config = ConfigDict(extra='allow')

    status: Literal['healthy', 'degraded', 'initializing', 'disabled']
    store: dict
    instances: dict[str, int]
    state: str | None = None
    sources: list[_DiscoverySource] | dict[str, str] | None = None
    last_scan_complete: bool | None = None
    last_error: str | None = None


def _decode(response: httpx.Response, model: type[T]) -> T:
    try:
        return model.model_validate_json(response.content)
    except ValidationError as exc:
        raise TriggerError(502, 'trigger_response_invalid', '节点返回的数据不符合 Trigger 契约') from exc


class CollectorService:
    def __init__(self):
        self._token = settings.trigger_token.strip()
        self._tokens = {addr: secret.get_secret_value().strip() for addr, secret in settings.trigger_tokens.items()}
        if not self._token and not any(self._tokens.values()):
            logger.warning('未配置 TRIGGER_TOKEN 或 TRIGGER_TOKENS，受保护的节点接口不可用')
        self.client = httpx.AsyncClient(timeout=settings.collector_timeout, trust_env=False)

    async def _request(self, method: str, host: str, port: int, path: str, *, public=False, **kwargs):
        address = f'{host}:{port}'
        headers = {}
        if not public:
            token = self._tokens.get(address, self._token)
            if not token:
                raise TriggerError(503, 'trigger_token_missing', 'Manager 未配置此节点的 Trigger 令牌')
            headers['X-JobLens-Token'] = token
        try:
            response = await self.client.request(method, f'http://{address}{path}', headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise TriggerError(504, 'trigger_timeout', '连接或等待 JobLens 节点响应超时') from exc
        except (httpx.RequestError, httpx.InvalidURL) as exc:
            raise TriggerError(502, 'trigger_unreachable', '无法访问 JobLens 节点，请检查注册地址和监听端口') from exc
        self._check_response(response, path)
        return response

    @staticmethod
    def _check_response(response: httpx.Response, path: str) -> None:
        if response.is_success:
            return
        status = response.status_code
        if status in (401, 403):
            # A node-side 401 must not invalidate the browser's Manager session.
            raise TriggerError(502, 'trigger_auth_failed', f'节点拒绝 Manager 的 Trigger 令牌（HTTP {status}）')
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        code = body.get('code') if isinstance(body.get('code'), str) else None
        if status == 503 and code == 'auth_unconfigured':
            raise TriggerError(503, code, '节点未配置 JOBLENS_TRIGGER_TOKEN')
        if status in (404, 405) and path.startswith('/joblens/v2/') and not code:
            raise TriggerError(502, 'trigger_v2_unsupported', '节点不支持此 Trigger v2 接口，请确认版本为 0.4.1 或更新')
        if status in (400, 404, 409):
            message = body.get('message')
            candidates = body.get('candidates')
            raise TriggerError(status, code or 'trigger_rejected',
                               message if isinstance(message, str) else f'节点拒绝请求（HTTP {status}）',
                               [item for item in candidates if isinstance(item, str)] if isinstance(candidates, list) else None)
        request_id = body.get('request_id')
        correlation = f'，request_id={request_id}' if isinstance(request_id, str) else ''
        raise TriggerError(status if status in (503, 504) else 502, code or 'trigger_failed',
                           f'节点处理请求失败（HTTP {status}{correlation}）')

    async def get_jobs(self, host: str, port: int) -> list[JobInfo]:
        records = []
        params: dict[str, str | int] = {'limit': 1000}
        cursors = set()
        while True:
            page = _decode(await self._request('GET', host, port, JOBS, params=params), JobPage)
            records.extend(page.records)
            if page.next_cursor is None:
                return records
            if not page.next_cursor or page.next_cursor in cursors:
                raise TriggerError(502, 'trigger_cursor_invalid', '节点返回无效或重复的作业游标')
            cursors.add(page.next_cursor)
            params['cursor'] = page.next_cursor

    async def get_job(self, host: str, port: int, job_id: str) -> JobInfo:
        return _decode(await self._request('GET', host, port, f'{JOBS}/{job_id}'), JobInfo)

    async def create_job(self, host: str, port: int, job: JobCreateRequest) -> JobInfo:
        available = set(await self.get_job_collectors(host, port))
        unknown = sorted(set(job.Lens) - available)
        if unknown:
            raise TriggerError(400, 'unknown_collector', f'节点未配置以下作业级采集器：{", ".join(unknown)}')
        payload = job.model_dump(exclude={'service_id'}, exclude_none=True)
        if job.type == 'job.condor':
            # Core fills collector_host from the local default before it checks
            # namespace aliases; carry the explicit pool in the typed facts too.
            payload['sub_attr'].update(collector_host=job.clusterName, scheduler_name=job.clusterTag)
        created = _decode(await self._request('POST', host, port, JOBS, json=payload), JobCreated)
        try:
            return await self.get_job(host, port, created.JobID)
        except TriggerError as exc:
            raise TriggerError(502, 'trigger_created_readback_failed',
                               f'作业 {created.JobID} 已登记，但回读失败：{exc.issue.message}；请先刷新列表，不要重复创建') from exc

    async def erase_job(self, host: str, port: int, job_id: str) -> JobErased:
        result = _decode(await self._request('DELETE', host, port, f'{JOBS}/{job_id}'), JobErased)
        if job_id not in result.erased_instances or result.deleted_count != 1:
            raise TriggerError(502, 'trigger_erase_unconfirmed', '节点未确认删除指定作业')
        return result

    async def stop_job(self, host: str, port: int, job_id: str) -> JobStopped:
        result = _decode(await self._request('POST', host, port, f'{JOBS}/{job_id}/stop'), JobStopped)
        if result.stopped_count != 1:
            raise TriggerError(404, 'job_not_found', '节点未找到可停止的作业')
        return result

    async def get_collection(self, host: str, port: int, job_id: str) -> CollectionSelection:
        return _decode(await self._request('GET', host, port, f'{JOBS}/{job_id}/collection'), CollectionSelection)

    async def update_collection(self, host: str, port: int, job_id: str, selection: CollectionUpdate) -> CollectionCommand:
        return _decode(await self._request('PUT', host, port, f'{JOBS}/{job_id}/collection',
                                           json=selection.model_dump(exclude_none=True)), CollectionCommand)

    async def reset_collection(self, host: str, port: int, job_id: str) -> CollectionCommand:
        return _decode(await self._request('DELETE', host, port, f'{JOBS}/{job_id}/collection'), CollectionCommand)

    async def get_job_count(self, host: str, port: int) -> JobCount:
        return _decode(await self._request('GET', host, port, f'{JOBS}/count'), JobCount)

    async def get_status(self, host: str, port: int) -> JobLensStatus:
        return _decode(await self._request('GET', host, port, '/joblens/v2/status'), JobLensStatus)

    async def get_job_collectors(self, host: str, port: int) -> list[str]:
        res = await self._request('GET', host, port, '/joblens/collectors/status')
        return [item.name for item in _decode(res, _CollectorStatus).collectors if item.scope == 'job']

    async def get_collector_perf(self, host: str, port: int) -> list[CollectorPerf]:
        res = await self._request('GET', host, port, '/joblens/collectors/perf')
        return _decode(res, _CollectorPerformance).collectors_perf

    async def get_writer_perf(self, host: str, port: int) -> list[WriterPerf]:
        res = await self._request('GET', host, port, '/joblens/writers/perf')
        return _decode(res, _WriterPerformance).writers_perf

    async def get_writer_info(self, host: str, port: int, writer_name: str) -> WriterInfo:
        return _decode(await self._request('GET', host, port, f'/joblens/writers/{quote(writer_name, safe="")}/info'), WriterInfo)

    async def check_health(self, host: str, port: int) -> bool:
        try:
            return _decode(await self._request('GET', host, port, '/joblens/healthy', public=True), _ProcessHealth).healthy
        except TriggerError as exc:
            logger.warning('节点进程探活失败: %s:%s, %s', host, port, exc.issue.code)
            return False

    async def get_prometheus_metrics(self, host: str, port: int) -> str:
        return (await self._request('GET', host, port, '/metrics', public=True)).text

    async def close(self):
        await self.client.aclose()
