import asyncio
from fastapi import APIRouter, HTTPException, Query
from typing import List
from backend.services import RegistryService, CollectorService
from backend.models import CollectorPerf, WriterPerf, WriterInfo, ServiceMetrics, PrometheusMetrics
from backend.common.logger import logger
from backend.services.collector_service import TriggerError

router = APIRouter()
registry_service = RegistryService()
collector_service = CollectorService()


@router.get("/services/{service_id}/collectors", response_model=List[CollectorPerf])
async def get_collector_performance(service_id: str):
    try:
        service = await registry_service.get_service(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="服务不存在")
        
        return await collector_service.get_collector_perf(service.host, service.port)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取采集器性能失败: service_id={service_id}, error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取采集器性能失败: {str(e)}")


@router.get("/services/{service_id}/writers", response_model=List[WriterPerf])
async def get_writer_performance(service_id: str):
    try:
        service = await registry_service.get_service(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="服务不存在")
        
        return await collector_service.get_writer_perf(service.host, service.port)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取Writer性能失败: service_id={service_id}, error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取Writer性能失败: {str(e)}")


@router.get("/services/{service_id}/writers/{writer_name}", response_model=WriterInfo)
async def get_writer_info(service_id: str, writer_name: str):
    try:
        service = await registry_service.get_service(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="服务不存在")
        
        return await collector_service.get_writer_info(service.host, service.port, writer_name)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取Writer信息失败: service_id={service_id}, writer_name={writer_name}, error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取Writer信息失败: {str(e)}")


@router.get("/services/{service_id}/all", response_model=ServiceMetrics)
async def get_all_metrics(service_id: str):
    try:
        service = await registry_service.get_service(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="服务不存在")
        
        collectors, writers = await asyncio.gather(
            collector_service.get_collector_perf(service.host, service.port),
            collector_service.get_writer_perf(service.host, service.port),
            return_exceptions=True,
        )
        
        errors = {}
        if isinstance(collectors, TriggerError):
            errors['collectors'] = collectors.issue
            collectors = None
        elif isinstance(collectors, BaseException):
            raise collectors
        if isinstance(writers, TriggerError):
            errors['writers'] = writers.issue
            writers = None
        elif isinstance(writers, BaseException):
            raise writers

        return ServiceMetrics(
            service_id=service_id,
            service_name=service.name or service_id,
            collectors=collectors,
            writers=writers,
            errors=errors,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取服务指标失败: service_id={service_id}, error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取服务指标失败: {str(e)}")


@router.get("/services/{service_id}/prometheus", response_model=PrometheusMetrics)
async def get_prometheus_metrics(service_id: str):
    try:
        service = await registry_service.get_service(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="服务不存在")
        
        metrics_text = await collector_service.get_prometheus_metrics(service.host, service.port)
        return PrometheusMetrics(content=metrics_text)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取Prometheus指标失败: service_id={service_id}, error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取Prometheus指标失败: {str(e)}")


@router.get("/registry")
async def get_registry_metrics():
    try:
        health = await registry_service.get_registry_health()
        stats = await registry_service.get_registry_stats()
        
        return {
            "registry_health": health,
            "registry_stats": stats,
        }
    except Exception as e:
        logger.error(f"获取注册中心指标失败: error={str(e)}")
        raise HTTPException(status_code=500, detail=f"获取注册中心指标失败: {str(e)}")
