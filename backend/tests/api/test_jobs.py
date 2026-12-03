"""jobs路由的API端点测试"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
import httpx
from datetime import datetime
from backend.main import app
from backend.services.collector_service import TriggerError


class TestJobsAPI:
    @pytest.fixture
    async def client(self):
        transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 12345))
        async with httpx.AsyncClient(transport=transport, base_url='http://manager.test') as client:
            yield client

    @pytest.fixture
    def mock_services(self):
        from backend.routers import jobs as jobs_module

        original_registry = jobs_module.registry_service
        original_collector = jobs_module.collector_service

        registry_mock = AsyncMock()
        collector_mock = AsyncMock()
        jobs_module.registry_service = registry_mock
        jobs_module.collector_service = collector_mock

        yield {
            "registry": registry_mock,
            "collector": collector_mock
        }

        jobs_module.registry_service = original_registry
        jobs_module.collector_service = original_collector

    @pytest.fixture
    def sample_service(self):
        from backend.models.service import ServiceInfo
        return ServiceInfo(
            service_id="svc-123",
            name="test-service",
            host="localhost",
            port=8080,
            base_url="http://localhost:8080",
            version="1.0.0",
            status="healthy",
            registered_at=datetime.now().isoformat(),
            last_heartbeat=datetime.now().isoformat()
        )

    @pytest.fixture
    def sample_job(self):
        from backend.models.job import JobInfo
        return JobInfo(
            JobID="1", JobNativeID="", scheduler_type="", clusterName="", clusterTag="",
            step_id="", state="active", revision=1, schema_version=2, source="manual",
            identity_complete=False, mode="manual", desired_collectors=["collector-1"],
            pid_identities=[{"pid": 1001, "start_ticks": 1234, "boot_id": "fixture"}],
        )

    # ─── GET / - 获取所有作业 ───

    @pytest.mark.asyncio
    async def test_list_all_jobs_success(self, client, mock_services, sample_service, sample_job):
        mock_services["registry"].get_services.return_value = [sample_service]
        mock_services["collector"].get_jobs.return_value = [sample_job]
        response = await client.get("/api/jobs")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["service_id"] == "svc-123"

    @pytest.mark.asyncio
    async def test_list_all_jobs_filter_by_service(self, client, mock_services, sample_service, sample_job):
        mock_services["registry"].get_services.return_value = [sample_service]
        mock_services["collector"].get_jobs.return_value = [sample_job]
        response = await client.get("/api/jobs?service_ids=svc-123")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_list_all_jobs_empty(self, client, mock_services):
        mock_services["registry"].get_services.return_value = []
        response = await client.get("/api/jobs")
        assert response.status_code == 200
        assert response.json() == []

    # ─── GET /{job_id} - 获取作业详情 ───

    @pytest.mark.asyncio
    async def test_get_job_success(self, client, mock_services, sample_service, sample_job):
        mock_services["registry"].get_service.return_value = sample_service
        mock_services["collector"].get_job.return_value = sample_job
        response = await client.get("/api/jobs/1?service_id=svc-123")
        assert response.status_code == 200
        assert response.json()["JobID"] == "1"

    @pytest.mark.asyncio
    async def test_get_job_service_not_found(self, client, mock_services):
        mock_services["registry"].get_service.return_value = None
        response = await client.get("/api/jobs/1?service_id=ghost")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_job_not_found(self, client, mock_services, sample_service):
        mock_services["registry"].get_service.return_value = sample_service
        mock_services["collector"].get_job.side_effect = TriggerError(404, "not_found", "no job")
        response = await client.get("/api/jobs/999?service_id=svc-123")
        assert response.status_code == 404

    # ─── POST / - 创建作业 ───

    @pytest.mark.asyncio
    async def test_create_job_success(self, client, mock_services, sample_service, sample_job):
        mock_services["registry"].get_service.return_value = sample_service
        mock_services["collector"].create_job.return_value = sample_job
        response = await client.post("/api/jobs", json={
            "service_id": "svc-123",
            "type": "job.common",
            "JobPIDs": [1001],
            "Lens": ["test_lens"]
        })
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_create_job_service_not_found(self, client, mock_services):
        mock_services["registry"].get_service.return_value = None
        response = await client.post("/api/jobs", json={
            "service_id": "ghost",
            "type": "job.common",
            "JobPIDs": [1001],
            "Lens": ["test"]
        })
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_create_condor_job_without_native_identity(self, client, mock_services, sample_service):
        mock_services["registry"].get_service.return_value = sample_service
        response = await client.post("/api/jobs", json={
            "service_id": "svc-123",
            "type": "job.condor",
            "JobPIDs": [1001],
            "Lens": ["test"]
        })
        assert response.status_code == 422

    # ─── DELETE /{job_id} - 删除作业 ───

    @pytest.mark.asyncio
    async def test_delete_job_success(self, client, mock_services, sample_service):
        mock_services["registry"].get_service.return_value = sample_service
        mock_services["collector"].erase_job.return_value = {
            "status": "success", "mode": "erase", "record_retained": False,
            "deleted_count": 1, "erased_instances": ["1"],
        }
        response = await client.delete("/api/jobs/1?service_id=svc-123")
        assert response.status_code == 200
        assert response.json()["erased_instances"] == ["1"]

    @pytest.mark.asyncio
    async def test_delete_job_service_not_found(self, client, mock_services):
        mock_services["registry"].get_service.return_value = None
        response = await client.delete("/api/jobs/1?service_id=ghost")
        assert response.status_code == 404

    # ─── GET /{service_id}/count - 作业数量 ───

    @pytest.mark.asyncio
    async def test_get_job_count_success(self, client, mock_services, sample_service):
        from backend.models.job import JobCount
        mock_services["registry"].get_service.return_value = sample_service
        mock_services["collector"].get_job_count.return_value = JobCount(job_count=5, status="ok")
        response = await client.get("/api/jobs/svc-123/count")
        assert response.status_code == 200
        assert response.json()["job_count"] == 5

    @pytest.mark.asyncio
    async def test_get_job_count_service_not_found(self, client, mock_services):
        mock_services["registry"].get_service.return_value = None
        response = await client.get("/api/jobs/ghost/count")
        assert response.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
