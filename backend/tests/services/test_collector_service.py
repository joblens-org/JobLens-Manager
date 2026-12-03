"""Pin the Manager wire contract to JobLens ver-0.4.1 (no legacy fallback)."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.main import app
from backend.config import settings
from backend.routers import jobs, metrics
from backend.services.collector_service import CollectorService

JOB_ID = '18446744073709551614'
HOST = 'node-a.test'
PORT = 7592
NODE = SimpleNamespace(service_id='node-a', name='Node A', host=HOST, port=PORT)
RECORD = {
    'JobID': JOB_ID, 'JobNativeID': '172.0', 'scheduler_type': 'condor',
    'clusterName': 'pool.example', 'clusterTag': 'schedd.example', 'step_id': '',
    'state': 'active', 'schema_version': 2, 'revision': 3, 'source': 'condor',
    'identity_complete': True, 'mode': 'manual', 'desired_collectors': ['cpu'],
    'pid_identities': [{'pid': 123, 'start_ticks': 456, 'boot_id': 'fixture'}],
    'attributes': {'cluster_id': 172, 'proc_id': 0}, 'manager': None,
}
CREATE = {
    'service_id': 'node-a', 'type': 'job.condor', 'JobPIDs': [123], 'Lens': ['cpu'],
    'clusterName': 'pool.example', 'clusterTag': 'schedd.example',
    'sub_attr': {'cluster_id': 172, 'proc_id': 0, 'starter_pid': 999,
                 'slots_cgroup_path': '/sys/fs/cgroup/condor/test-job'},
}


@pytest.fixture
async def wire(monkeypatch):
    clients = []

    async def install(respond, token='manager-test-token'):
        monkeypatch.setattr(settings, 'trigger_token', token)
        collector = CollectorService()
        transport = httpx.MockTransport(respond)
        original = collector.client
        collector.client = httpx.AsyncClient(transport=transport, headers=original.headers)
        await original.aclose()
        clients.append(collector)
        registry = SimpleNamespace(get_service=AsyncMock(return_value=NODE),
                                   get_services=AsyncMock(return_value=[NODE]))
        for module in (jobs, metrics):
            monkeypatch.setattr(module, 'collector_service', collector)
            monkeypatch.setattr(module, 'registry_service', registry)
        return collector

    yield install
    for collector in clients:
        await collector.close()


@pytest.fixture
async def api():
    transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 12345))
    async with httpx.AsyncClient(transport=transport, base_url='http://manager.test') as client:
        yield client


@pytest.mark.asyncio
async def test_lists_all_v2_pages_with_exact_job_id(wire, api):
    calls = []

    def respond(req):
        calls.append(req.url.params.get('cursor'))
        assert req.url.path == '/joblens/v2/jobs'
        assert req.headers['X-JobLens-Token'] == 'manager-test-token'
        first = len(calls) == 1
        return httpx.Response(200, json={
            'status': 'ok', 'snapshot_revision': 3,
            'records': [RECORD if first else dict(RECORD, JobID='12345')],
            'next_cursor': 'opaque+/=' if first else None,
        })

    await wire(respond)
    response = await api.get('/api/jobs?service_ids=node-a')
    assert response.status_code == 200
    assert [item['JobID'] for item in response.json()[0]['jobs']] == [JOB_ID, '12345']
    assert calls == [None, 'opaque+/=']


@pytest.mark.asyncio
async def test_condor_create_uses_native_facts_and_assigned_handle(wire, api):
    import json
    calls = []

    def respond(req):
        calls.append((req.method, req.url.path))
        if req.url.path == '/joblens/collectors/status':
            return httpx.Response(200, json={'status': 'ok', 'collectors': [{'name': 'cpu', 'scope': 'job'}]})
        if req.method == 'POST':
            assert json.loads(req.content) == {
                'type': 'job.condor', 'JobPIDs': [123], 'Lens': ['cpu'],
                'clusterName': 'pool.example', 'clusterTag': 'schedd.example',
                'sub_attr': {'cluster_id': 172, 'proc_id': 0,
                             'collector_host': 'pool.example', 'scheduler_name': 'schedd.example',
                             'starter_pid': 999, 'slots_cgroup_path': '/sys/fs/cgroup/condor/test-job'},
            }
            return httpx.Response(200, json={'status': 'success', 'JobID': JOB_ID,
                                            'revision': 3, 'mode': 'manual', 'desired_collectors': ['cpu']})
        return httpx.Response(200, json=dict(RECORD, status='ok'))

    await wire(respond)
    response = await api.post('/api/jobs', json=CREATE)
    assert response.status_code == 200
    assert response.json()['JobID'] == JOB_ID
    assert calls == [('GET', '/joblens/collectors/status'),
                     ('POST', '/joblens/v2/jobs'), ('GET', f'/joblens/v2/jobs/{JOB_ID}')]


@pytest.mark.asyncio
async def test_delete_erases_by_handle_and_stop_retains(wire, api):
    calls = []

    def respond(req):
        calls.append((req.method, req.url.path))
        if req.method == 'DELETE':
            return httpx.Response(200, json={'status': 'success', 'mode': 'erase',
                'record_retained': False, 'deleted_count': 1, 'erased_instances': [JOB_ID]})
        return httpx.Response(200, json={'status': 'success', 'mode': 'stop',
                'record_retained': True, 'stopped_count': 1, 'stopped_instances': [JOB_ID], 'apply_errors': []})

    await wire(respond)
    response = await api.delete(f'/api/jobs/{JOB_ID}?service_id=node-a')
    assert response.status_code == 200
    response = await api.post(f'/api/jobs/{JOB_ID}/stop?service_id=node-a')
    assert response.status_code == 200
    assert response.json()['record_retained'] is True
    assert calls == [('DELETE', f'/joblens/v2/jobs/{JOB_ID}'), ('POST', f'/joblens/v2/jobs/{JOB_ID}/stop')]


@pytest.mark.asyncio
@pytest.mark.parametrize(('status', 'body', 'expected'), [
    (403, {'code': 'forbidden', 'error': 'invalid token'}, 'trigger_auth_failed'),
    (503, {'code': 'auth_unconfigured', 'error': 'not configured'}, 'auth_unconfigured'),
    (404, None, 'trigger_v2_unsupported'),
])
async def test_node_errors_never_become_successful_empty_result(wire, api, status, body, expected):
    calls = []

    def respond(req):
        calls.append(req.url.path)
        if body is None:
            return httpx.Response(status, text='<html>Not Found</html>')
        return httpx.Response(status, json=body)

    await wire(respond)
    response = await api.get('/api/jobs?service_ids=node-a')
    assert response.status_code == 200
    assert response.json()[0]['error']['code'] == expected
    assert response.json()[0]['jobs'] is None
    assert calls == ['/joblens/v2/jobs']


@pytest.mark.asyncio
async def test_reads_current_writer_info_and_keeps_performance_error(wire, api):
    writer_info = {'name': 'prmxs_writer', 'type': 'PrometheusExporterWriter',
                   'config_name': 'prom_cfg', 'series_count': 4, 'job_count': 2, 'invalid_samples': 1}

    def respond(req):
        if req.url.path.endswith('/info'):
            return httpx.Response(200, json=writer_info)
        if req.url.path == '/joblens/writers/perf':
            return httpx.Response(200, json={'status': 'ok', 'writers_perf': []})
        return httpx.Response(503, json={'error': 'internal error', 'request_id': 'fixture'})

    await wire(respond)
    info = await api.get('/api/metrics/services/node-a/writers/prmxs_writer')
    assert info.status_code == 200
    assert info.json() == writer_info
    summary = (await api.get('/api/metrics/services/node-a/all')).json()
    assert summary['collectors'] is None
    assert summary['writers'] == []
    assert summary['errors']['collectors']['status'] == 503


@pytest.mark.asyncio
async def test_missing_manager_token_fails_locally_but_public_metrics_stay_public(wire, api):
    calls = []

    def respond(req):
        calls.append(req.url.path)
        assert 'X-JobLens-Token' not in req.headers
        return httpx.Response(200, text='# fixture\n')

    await wire(respond, token=' ')
    response = await api.get('/api/jobs/node-a/count')
    assert response.status_code == 503
    assert response.json()['detail']['code'] == 'trigger_token_missing'
    response = await api.get('/api/metrics/services/node-a/prometheus')
    assert response.status_code == 200
    assert calls == ['/metrics']


@pytest.mark.asyncio
async def test_node_specific_token_overrides_default_without_sending_it_to_public_path(wire, monkeypatch):
    monkeypatch.setenv('TRIGGER_TOKENS', '{"node-a.test:7592":"node-token"}')
    monkeypatch.setattr(settings, 'trigger_tokens', type(settings)().trigger_tokens, raising=False)
    calls = []

    def respond(req):
        calls.append((req.url.host, req.url.path, req.headers.get('X-JobLens-Token')))
        if req.url.path == '/metrics':
            return httpx.Response(200, text='# fixture\n')
        return httpx.Response(200, json={'status': 'ok', 'job_count': 1})

    collector = await wire(respond)
    await collector.get_job_count(HOST, PORT)
    await collector.get_job_count('node-b.test', PORT)
    await collector.get_prometheus_metrics(HOST, PORT)
    assert calls == [(HOST, '/joblens/v2/jobs/count', 'node-token'),
                     ('node-b.test', '/joblens/v2/jobs/count', 'manager-test-token'),
                     (HOST, '/metrics', None)]


@pytest.mark.asyncio
async def test_collection_read_update_reset_use_current_revision(wire, api):
    import json
    selection = {'JobID': JOB_ID, 'revision': 42, 'mode': 'manual', 'desired_collectors': ['cpu'],
                 'applied_collectors': [], 'draining': False, 'errors': []}
    calls = []

    def respond(req):
        assert req.url.path == f'/joblens/v2/jobs/{JOB_ID}/collection'
        calls.append(req.method)
        if req.method == 'GET':
            return httpx.Response(200, json={'status': 'ok', **selection})
        if req.method == 'PUT':
            assert json.loads(req.content) == {'collectors': ['cpu'], 'expected_revision': 42}
            return httpx.Response(200, json={'status': 'accepted', 'targets': [selection]})
        assert not req.content
        return httpx.Response(200, json={'status': 'accepted', 'targets': [dict(selection, mode='auto')]})

    await wire(respond)
    url = f'/api/jobs/{JOB_ID}/collection?service_id=node-a'
    status = await api.get(url)
    assert status.json()['applied_collectors'] == []
    edited = await api.put(url, json={'collectors': ['cpu'], 'expected_revision': 42})
    assert edited.json()['targets'][0]['desired_collectors'] == ['cpu']
    reset = await api.delete(url)
    assert reset.json()['targets'][0]['mode'] == 'auto'
    assert calls == ['GET', 'PUT', 'DELETE']


@pytest.mark.asyncio
async def test_cursor_conflict_never_leaks_partial_snapshot(wire, api):
    def respond(req):
        if req.url.params.get('cursor'):
            return httpx.Response(409, json={'code': 'cursor_invalidated', 'message': 'refresh needed'})
        return httpx.Response(200, json={'status': 'ok', 'records': [RECORD],
                                         'snapshot_revision': 1, 'next_cursor': 'next'})

    await wire(respond)
    result = (await api.get('/api/jobs?service_ids=node-a')).json()[0]
    assert result['jobs'] is None
    assert result['error']['code'] == 'cursor_invalidated'


@pytest.mark.asyncio
async def test_job_not_found_is_distinct_from_v2_missing(wire, api):
    await wire(lambda req: httpx.Response(404, json={'code': 'not_found', 'message': 'no job'}))
    response = await api.get(f'/api/jobs/{JOB_ID}?service_id=node-a')
    assert response.status_code == 404
    assert response.json()['detail']['code'] == 'not_found'


@pytest.mark.asyncio
async def test_unsupported_identity_does_not_retry_create_as_update(wire, api):
    calls = []

    def respond(req):
        calls.append((req.method, req.url.path))
        if req.url.path == '/joblens/collectors/status':
            return httpx.Response(200, json={'status': 'ok', 'collectors': [{'name': 'cpu', 'scope': 'job'}]})
        return httpx.Response(409, json={'code': 'already_exists', 'message': 'duplicate'})

    await wire(respond)
    response = await api.post('/api/jobs', json=CREATE)
    assert response.status_code == 409
    assert response.json()['detail']['code'] == 'already_exists'
    assert calls == [('GET', '/joblens/collectors/status'), ('POST', '/joblens/v2/jobs')]


@pytest.mark.asyncio
async def test_manager_uses_v2_subsystem_status_and_separate_public_liveness(wire, api, monkeypatch):
    from backend.routers import services

    probes = []

    def respond(req):
        probes.append(req.url.path)
        if req.url.path == '/joblens/healthy':
            assert 'X-JobLens-Token' not in req.headers
            return httpx.Response(200, json={'healthy': True})
        return httpx.Response(200, json={'status': 'healthy', 'store': {'enabled': True}, 'instances': {'active': 3},
                                        'state': 'degraded', 'sources': [{'name': 'condor', 'started': False,
                                                                           'start_note': 'fixture source failure'}],
                                        'last_scan_complete': False, 'last_error': 'fixture probe failed'})

    collector = await wire(respond)
    service = SimpleNamespace(**vars(NODE), status='unhealthy', last_heartbeat=None, version='0.4.1')
    monkeypatch.setattr(services, 'collector_service', collector)
    monkeypatch.setattr(services, 'registry_service', SimpleNamespace(get_service=AsyncMock(return_value=service)))
    health = await api.get('/api/services/node-a/health')
    assert health.json()['collector_healthy'] is True
    assert health.json()['registry_healthy'] is False
    status = await api.get('/api/services/node-a/joblens-status')
    assert status.json()['status'] == 'healthy'
    assert status.json()['state'] == 'degraded'
    assert status.json()['sources'][0]['start_note'] == 'fixture source failure'
    assert status.json()['last_scan_complete'] is False
    assert probes == ['/joblens/healthy', '/joblens/v2/status']


def test_empty_compose_override_does_not_prevent_manager_start(monkeypatch):
    monkeypatch.setenv('TRIGGER_TOKENS', '')
    monkeypatch.setenv('TRIGGER_TOKEN', 'synthetic-placeholder')
    config = type(settings)(_env_file=None)
    assert config.trigger_tokens == {}
    assert config.trigger_token == 'synthetic-placeholder'


@pytest.mark.asyncio
async def test_creation_options_are_configured_job_collectors_only(wire, api):
    def respond(req):
        assert req.url.path == '/joblens/collectors/status'
        return httpx.Response(200, json={'status': 'ok', 'collectors': [
            {'name': 'site_cpu', 'scope': 'job'}, {'name': 'site_load', 'scope': 'system'},
            {'name': 'unknown_type', 'scope': 'undefined'},
        ]})

    await wire(respond)
    response = await api.get('/api/jobs/node-a/collectors')
    assert response.status_code == 200
    assert response.json() == ['site_cpu']


@pytest.mark.asyncio
async def test_create_requires_collectors_still_configured_on_target(wire, api):
    calls = []

    def respond(req):
        calls.append((req.method, req.url.path))
        assert req.method == 'GET'
        assert req.url.path == '/joblens/collectors/status'
        return httpx.Response(200, json={'status': 'ok', 'collectors': [{'name': 'cpu', 'scope': 'job'},
                                                                       {'name': 'sys', 'scope': 'system'}]})

    await wire(respond)
    response = await api.post('/api/jobs', json={'service_id': 'node-a', 'type': 'job.common', 'JobPIDs': [123], 'Lens': ['cpu', 'sys', 'stale']})
    assert response.status_code == 400
    assert response.json()['detail']['code'] == 'unknown_collector'
    assert calls == [('GET', '/joblens/collectors/status')]
