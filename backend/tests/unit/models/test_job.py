import pytest
from pydantic import TypeAdapter, ValidationError

from backend.models.job import JobCreateRequest, JobID


def test_uint64_handle_is_an_exact_string():
    assert TypeAdapter(JobID).validate_python('18446744073709551615') == '18446744073709551615'


@pytest.mark.parametrize('value', [9007199254740993, '18446744073709551616', '0', '0001', '-1', '1.0'])
def test_job_handle_rejects_numbers_outside_string_contract(value):
    with pytest.raises(ValidationError):
        TypeAdapter(JobID).validate_python(value)


@pytest.mark.parametrize('invalid', [
    {'slot': 'slot1'}, {'JobID': '1'}, {'JobPIDs': [True]}, {'JobPIDs': [0]},
    {'Lens': ['   ']}, {'Lens': []},
])
def test_create_rejects_legacy_fields_and_invalid_execution_data(invalid):
    body = {'type': 'job.common', 'service_id': 's1', 'JobPIDs': [42], 'Lens': ['cpu']}
    with pytest.raises(ValidationError):
        JobCreateRequest.model_validate(body | invalid)


@pytest.mark.parametrize('invalid', [
    {'clusterName': None}, {'clusterTag': ' '}, {'sub_attr': None},
    {'sub_attr': {'cluster_id': 0, 'proc_id': 0}},
    {'sub_attr': {'cluster_id': 172, 'proc_id': -1}},
])
def test_condor_needs_namespace_and_native_identity_not_a_slot(invalid):
    body = {'type': 'job.condor', 'service_id': 's1', 'JobPIDs': [42], 'Lens': ['cpu'],
            'clusterName': 'pool', 'clusterTag': 'schedd', 'sub_attr': {'cluster_id': 172, 'proc_id': 0}}
    assert JobCreateRequest.model_validate(body).sub_attr.cluster_id == 172
    with pytest.raises(ValidationError):
        JobCreateRequest.model_validate(body | invalid)
