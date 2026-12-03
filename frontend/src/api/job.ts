import { apiClient } from './config'

export interface TriggerIssue {
  status: number
  code: string
  message: string
  candidates?: string[]
}

export function triggerErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } } | undefined)?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') {
    return detail.message
  }
  return fallback
}

export interface JobInfo {
  JobID: string
  JobNativeID: string
  scheduler_type: string
  clusterName: string
  clusterTag: string
  step_id: string
  schema_version: number
  revision: number
  state: 'active' | 'closing'
  source: string
  identity_complete: boolean
  mode: string
  desired_collectors: string[]
  pid_identities: { pid: number; boot_id: string; start_ticks: number }[]
}

export interface JobListResponse {
  service_id: string
  service_name: string
  jobs: JobInfo[] | null
  error: TriggerIssue | null
}

export interface JobCount {
  job_count: number
  status: 'ok'
}

export interface JobCreateRequest {
  service_id: string
  type: 'job.condor' | 'job.common'
  JobPIDs: number[]
  Lens: string[]
  clusterName?: string
  clusterTag?: string
  sub_attr?: { cluster_id: number; proc_id: number; starter_pid?: number; slots_cgroup_path?: string }
}

export interface CollectionSelection {
  JobID: string
  revision: number
  mode: string
  desired_collectors: string[]
  applied_collectors: string[]
  draining: boolean
  errors: { code: string; message: string }[]
}

export interface CollectionCommand {
  status: 'accepted'
  targets: CollectionSelection[]
}

export interface JobStopped {
  record_retained: true
  apply_errors: { code: string; message: string }[]
}

export const jobApi = {
  async getAllJobs(): Promise<JobListResponse[]> {
    const response = await apiClient.get('/jobs')
    return response.data
  },

  async getJobsByServiceIds(serviceIds: string[]): Promise<JobListResponse[]> {
    const params = serviceIds.length ? { service_ids: serviceIds.join(',') } : {}
    const response = await apiClient.get('/jobs', { params })
    return response.data
  },

  async getJob(jobId: string, serviceId: string): Promise<JobInfo> {
    const response = await apiClient.get(`/jobs/${jobId}`, { params: { service_id: serviceId } })
    return response.data
  },

  async createJob(request: JobCreateRequest): Promise<JobInfo> {
    const response = await apiClient.post('/jobs', request)
    return response.data
  },

  async deleteJob(jobId: string, serviceId: string): Promise<void> {
    await apiClient.delete(`/jobs/${jobId}`, { params: { service_id: serviceId } })
  },

  async stopJob(jobId: string, serviceId: string): Promise<JobStopped> {
    const response = await apiClient.post(`/jobs/${jobId}/stop`, undefined, { params: { service_id: serviceId } })
    return response.data
  },

  async getCollection(jobId: string, serviceId: string): Promise<CollectionSelection> {
    const response = await apiClient.get(`/jobs/${jobId}/collection`, { params: { service_id: serviceId } })
    return response.data
  },

  async updateCollection(jobId: string, serviceId: string, collectors: string[], revision: number): Promise<CollectionCommand> {
    const response = await apiClient.put(`/jobs/${jobId}/collection`, { collectors, expected_revision: revision }, {
      params: { service_id: serviceId },
    })
    return response.data
  },

  async resetCollection(jobId: string, serviceId: string): Promise<CollectionCommand> {
    const response = await apiClient.delete(`/jobs/${jobId}/collection`, { params: { service_id: serviceId } })
    return response.data
  },

  async getCollectors(serviceId: string): Promise<string[]> {
    const response = await apiClient.get(`/jobs/${serviceId}/collectors`)
    return response.data
  },

  async getJobCount(serviceId: string): Promise<JobCount> {
    const response = await apiClient.get(`/jobs/${serviceId}/count`)
    return response.data
  },
}
