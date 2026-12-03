import asyncio

from fastapi import APIRouter, HTTPException, Query

from backend.models.job import (
    CollectionCommand, CollectionSelection, CollectionUpdate, JobCount, JobCreateRequest,
    JobErased, JobID, JobInfo, JobListResponse, JobStopped,
)
from backend.services import CollectorService, RegistryService
from backend.services.collector_service import TriggerError

router = APIRouter()
registry_service = RegistryService()
collector_service = CollectorService()


async def require_service(service_id: str):
    service = await registry_service.get_service(service_id)
    if not service:
        raise HTTPException(status_code=404, detail='服务不存在')
    return service


@router.get('', response_model=list[JobListResponse])
async def list_all_jobs(service_ids: str | None = Query(default=None, description='逗号分隔的服务 ID')):
    selected = {sid.strip() for sid in (service_ids or '').split(',') if sid.strip()}
    services = await registry_service.get_services()
    if selected:
        services = [s for s in services if s.service_id in selected]
        if not services:
            raise HTTPException(status_code=404, detail='选中的服务不存在')
    elif len(services) > 10:
        raise HTTPException(status_code=400, detail='服务过多，请先选择节点')

    concurrency = asyncio.Semaphore(8)

    async def load(service):
        identity = {'service_id': service.service_id, 'service_name': service.name or service.service_id}
        async with concurrency:
            try:
                records = await collector_service.get_jobs(service.host, service.port)
                return JobListResponse(**identity, jobs=records)
            except TriggerError as exc:
                return JobListResponse(**identity, error=exc.issue)

    return await asyncio.gather(*(load(service) for service in services))


@router.get('/{service_id}/count', response_model=JobCount)
async def get_job_count(service_id: str):
    service = await require_service(service_id)
    return await collector_service.get_job_count(service.host, service.port)


@router.get('/{service_id}/collectors', response_model=list[str])
async def get_job_collectors(service_id: str):
    service = await require_service(service_id)
    return await collector_service.get_job_collectors(service.host, service.port)


@router.get('/{job_id}', response_model=JobInfo)
async def get_job(job_id: JobID, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.get_job(service.host, service.port, job_id)


@router.post('', response_model=JobInfo)
async def create_job(job_request: JobCreateRequest):
    service = await require_service(job_request.service_id)
    return await collector_service.create_job(service.host, service.port, job_request)


@router.delete('/{job_id}', response_model=JobErased)
async def delete_job(job_id: JobID, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.erase_job(service.host, service.port, job_id)


@router.post('/{job_id}/stop', response_model=JobStopped)
async def stop_job(job_id: JobID, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.stop_job(service.host, service.port, job_id)


@router.get('/{job_id}/collection', response_model=CollectionSelection)
async def get_collection(job_id: JobID, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.get_collection(service.host, service.port, job_id)


@router.put('/{job_id}/collection', response_model=CollectionCommand)
async def update_collection(job_id: JobID, selection: CollectionUpdate, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.update_collection(service.host, service.port, job_id, selection)


@router.delete('/{job_id}/collection', response_model=CollectionCommand)
async def reset_collection(job_id: JobID, service_id: str = Query(..., description='服务 ID')):
    service = await require_service(service_id)
    return await collector_service.reset_collection(service.host, service.port, job_id)
