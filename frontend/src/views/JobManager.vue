<template>
  <div class="job-manager">
    <el-card>
      <template #header>
        <div class="card-header">
          <span class="card-title">{{ $t('job.title') }}</span>
          <el-button
            type="primary"
            @click="showCreateDialog = true"
            :size="isMobile ? 'small' : 'default'"
          >
            <el-icon><Plus /></el-icon>
            <span v-if="!isMobile">{{ $t('job.addJob') }}</span>
          </el-button>
        </div>
      </template>

      <div class="table-container" ref="tableContainerRef">
        <!-- 节点选择区域 -->
        <div class="service-selector">
          <div class="selector-header">
            <span class="selector-title">{{ $t('job.selectNodes') }}</span>
          </div>
          <div class="selector-controls">
            <el-input
              v-model="serviceSearchKeyword"
              :placeholder="$t('job.searchNodePlaceholder')"
              clearable
              :size="isMobile ? 'small' : 'default'"
              style="flex-basis: 200px"
            >
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
            <el-button @click="selectAllServices" :size="isMobile ? 'small' : 'default'">
              {{ $t('job.selectAll') }}
            </el-button>
            <el-button @click="clearSelectedServices" :size="isMobile ? 'small' : 'default'">
              {{ $t('job.clearSelection') }}
            </el-button>
            <el-button
              type="primary"
              @click="loadJobsForSelectedServices"
              :loading="loading"
              :size="isMobile ? 'small' : 'default'"
            >
              {{ $t('job.loadJobs') }}
            </el-button>
          </div>
          <div class="selected-services">
            <el-tag
              v-for="service in selectedServices"
              :key="service.id"
              closable
              @close="removeService(service.id)"
              :size="isMobile ? 'small' : 'default'"
            >
              {{ service.name }}
            </el-tag>
            <span v-if="selectedServices.length === 0" class="no-selection">
              {{ $t('job.noNodeSelected') }}
            </span>
          </div>
          <div class="service-list">
            <el-checkbox-group v-model="selectedServiceIds" class="service-checkbox-group">
              <el-checkbox
                v-for="service in filteredServices"
                :key="service.id"
                :label="service.id"
                class="service-checkbox"
              >
                {{ service.name }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </div>

        <!-- 筛选区域 -->
        <div class="filter-bar">
          <el-input
            v-model="filters.keyword"
            :placeholder="$t('job.searchPlaceholderDetail')"
            clearable
            :size="isMobile ? 'small' : 'default'"
            style="flex-basis: 240px"
          >
            <template #append>
              <el-button @click="onSearch" :size="isMobile ? 'small' : 'default'">{{ $t('common.search') }}</el-button>
            </template>
          </el-input>
          <el-select
            v-model="filters.subtype"
            :placeholder="$t('job.filterByType')"
            clearable
            :size="isMobile ? 'small' : 'default'"
            style="flex-basis: 160px"
          >
            <el-option v-for="type in subtypes" :key="type" :label="type" :value="type" />
          </el-select>
          <el-select
            v-model="filters.lenses"
            multiple
            :placeholder="$t('job.filterByLens')"
            clearable
            :size="isMobile ? 'small' : 'default'"
            style="flex-basis: 160px"
          >
            <el-option v-for="lens in allLenses" :key="lens" :label="lens" :value="lens" />
          </el-select>
          <el-button @click="clearFilters" :size="isMobile ? 'small' : 'default'">{{ $t('common.reset') }}</el-button>
          <div class="result-count">{{ $t('job.totalRecords', { count: filteredJobs.length }) }}</div>
        </div>

        <el-alert
          v-for="node in failedNodes"
          :key="node.service_id"
          type="error"
          :closable="false"
          :title="`${node.service_name}: ${node.error?.message}`"
        />
        <el-table
          v-loading="loading"
          :data="pageJobs"
          style="width: 100%"
          :size="isMobile ? 'small' : 'default'"
        >
          <el-table-column
            prop="service_name"
            :label="$t('job.belongService')"
            min-width="150"
            :show-overflow-tooltip="true"
          />
          <el-table-column prop="JobID" :label="$t('job.jobId')" min-width="160" show-overflow-tooltip />
          <el-table-column prop="JobNativeID" :label="$t('job.nativeId')" min-width="120" />
          <el-table-column prop="state" :label="$t('job.state')" width="90" />
          <el-table-column prop="scheduler_type" :label="$t('job.jobType')" width="120">
            <template #default="{ row }">
              <el-tag size="small">{{ row.scheduler_type || $t('job.commonJob') }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="$t('job.processId')" min-width="150">
            <template #default="{ row }">
              <div class="tag-list">
                <el-tag
                  v-for="pid in row.pid_identities.slice(0, 2)"
                  :key="pid.pid"
                  size="small"
                  class="tag-item"
                >
                  {{ pid.pid }}
                </el-tag>
                <el-tag v-if="row.pid_identities.length > 2" size="small" type="info">
                  +{{ row.pid_identities.length - 2 }}
                </el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="$t('job.desiredCollectors')" min-width="150">
            <template #default="{ row }">
              <div class="tag-list">
                <el-tag
                  v-for="lens in row.desired_collectors.slice(0, 2)"
                  :key="lens"
                  size="small"
                  class="tag-item"
                >
                  {{ lens }}
                </el-tag>
                <el-tag v-if="row.desired_collectors.length > 2" size="small" type="info">
                  +{{ row.desired_collectors.length - 2 }}
                </el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="$t('common.operation')" width="180" fixed="right">
            <template #default="{ row }">
              <el-button :disabled="row.state !== 'active'" @click="openCollection(row)">
                {{ $t('job.collection') }}
              </el-button>
              <el-button
                type="danger"
                :size="isMobile ? 'small' : 'default'"
                @click="deleteJob(row)"
              >
                {{ $t('common.delete') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-row justify="center" style="margin-top: 4px">
          <el-pagination
            v-model:current-page="currentPage"
            v-model:page-size="pageSize"
            :page-sizes="[10, 20, 50, 100]"
            layout="total, sizes, prev, pager, next, jumper"
            :total="filteredJobs.length"
            background
            @current-change="handlePageChange"
          />
        </el-row>
      </div>
    </el-card>

    <el-dialog
      v-model="showCreateDialog"
      :title="$t('job.addJob')"
      :width="isMobile ? '90%' : '600px'"
      @close="resetForm"
      class="create-dialog"
    >
      <el-form
        ref="formRef"
        :model="createForm"
        :rules="rules"
        :label-width="isMobile ? '100px' : '120px'"
        :label-position="isMobile ? 'top' : 'right'"
      >
        <el-form-item :label="$t('job.targetService')" prop="service_id">
          <el-select v-model="createForm.service_id" :placeholder="$t('job.selectServicePlaceholder')" style="width: 100%">
            <el-option
              v-for="service in services"
              :key="service.id"
              :label="service.name"
              :value="service.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item :label="$t('job.jobType')" prop="type">
          <el-radio-group v-model="createForm.type" class="radio-group">
            <el-radio value="job.condor">{{ $t('job.condorJob') }}</el-radio>
            <el-radio value="job.common">{{ $t('job.commonJob') }}</el-radio>
          </el-radio-group>
        </el-form-item>

        <template v-if="createForm.type === 'job.condor'">
          <el-form-item :label="$t('job.nativeId')" prop="native_id">
            <el-input v-model="createForm.native_id" placeholder="172.0" />
          </el-form-item>
          <el-form-item label="clusterName" prop="clusterName">
            <el-input v-model.trim="createForm.clusterName" />
          </el-form-item>
          <el-form-item label="clusterTag" prop="clusterTag">
            <el-input v-model.trim="createForm.clusterTag" />
          </el-form-item>
          <el-form-item :label="$t('job.condorStarter')">
            <el-input-number v-model="createForm.starter_pid" :min="1" :max="2147483647" :precision="0" />
          </el-form-item>
          <el-form-item :label="$t('job.condorCgroup')">
            <el-input v-model.trim="createForm.slots_cgroup_path" placeholder="/sys/fs/cgroup/..." />
          </el-form-item>
        </template>

        <el-form-item :label="$t('job.processId')" prop="JobPIDs">
          <el-select
            v-model="createForm.JobPIDs"
            multiple
            filterable
            allow-create
            :placeholder="$t('job.enterPidPlaceholder')"
            style="width: 100%"
          />
        </el-form-item>

        <el-form-item :label="$t('job.lens')" prop="Lens">
          <el-select
            v-model="createForm.Lens"
            multiple
            filterable
            :loading="createCollectorsLoading"
            :disabled="!createForm.service_id || !!createCollectorsError"
            :placeholder="$t('job.chooseCollectors')"
            style="width: 100%"
          >
            <el-option v-for="name in createCollectors" :key="name" :label="name" :value="name" />
          </el-select>
          <el-alert v-if="createCollectorsError" :title="createCollectorsError" type="error" :closable="false" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="showCreateDialog = false">{{ $t('common.cancel') }}</el-button>
        <el-button type="primary" @click="createJob" :loading="creating">{{ $t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="showCollectionDialog" :title="$t('job.collection')" :width="isMobile ? '90%' : '600px'" :close-on-click-modal="!collectionBusy">
      <el-alert v-if="collectionError" :title="collectionError" type="warning" :closable="false" />
      <div v-if="collection" v-loading="collectionBusy">
        <p>{{ $t('job.jobId') }}: {{ collection.JobID }} · {{ collection.mode }}</p>
        <p>{{ $t('job.desiredCollectors') }}: {{ collection.desired_collectors.join(', ') || '—' }}</p>
        <p>{{ $t('job.appliedCollectors') }}: {{ collection.applied_collectors.join(', ') || '—' }}</p>
        <p v-if="collection.draining">{{ $t('job.collectionDraining') }}</p>
        <el-alert v-for="(error, index) in collection.errors" :key="index" :title="error.message" type="warning" :closable="false" />
        <el-alert v-if="collectionOptionsError" :title="collectionOptionsError" type="error" :closable="false" />
        <el-select v-model="nextCollectors" multiple filterable :disabled="!!collectionOptionsError" :placeholder="$t('job.chooseCollectors')" style="width: 100%">
          <el-option v-for="name in collectionOptions" :key="name" :label="name" :value="name" />
        </el-select>
      </div>
      <template #footer>
        <el-button :disabled="collectionBusy" @click="refreshCollection">{{ $t('job.refreshCollection') }}</el-button>
        <el-button :disabled="!collection || collectionBusy" @click="changeCollection('stop')">{{ $t('job.stopCollection') }}</el-button>
        <el-button :disabled="!collection || collectionBusy" @click="changeCollection('reset')">{{ $t('job.resetCollection') }}</el-button>
        <el-button type="primary" :disabled="!collection || collectionBusy || !nextCollectors.length || !!collectionOptionsError" @click="changeCollection('apply')">{{ $t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, computed, nextTick, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { jobApi, serviceApi, triggerErrorMessage } from '@/api'
import type { CollectionSelection, JobListResponse, JobCreateRequest, ServiceInfo } from '@/api'
import type { JobInfo } from '@/api/job'

interface JobEntry extends JobInfo {
  service_name: string
  service_id: string
}

const { t } = useI18n()

const loading = ref(false)
const showCreateDialog = ref(false)
const creating = ref(false)
const jobResponses = ref<JobListResponse[]>([])
const services = ref<ServiceInfo[]>([])
const isMobile = ref(window.innerWidth <= 768)

// 节点选择相关
const serviceSearchKeyword = ref('')
const selectedServiceIds = ref<string[]>([])

const currentPage = ref(1)
const pageSize = ref(10)

const formRef = ref()
const emptyForm = () => ({
  service_id: '',
  type: 'job.common' as JobCreateRequest['type'],
  JobPIDs: [] as (string | number)[],
  Lens: [] as string[],
  native_id: '',
  clusterName: '',
  clusterTag: '',
  starter_pid: undefined as number | undefined,
  slots_cgroup_path: '',
})
const createForm = ref(emptyForm())
const createCollectors = ref<string[]>([])
const createCollectorsError = ref('')
const createCollectorsLoading = ref(false)
watch(() => createForm.value.service_id, async (serviceId, _, onCleanup) => {
  let outdated = false
  onCleanup(() => { outdated = true })
  createForm.value.Lens = []
  createCollectors.value = []
  createCollectorsError.value = ''
  createCollectorsLoading.value = !!serviceId
  if (!serviceId) return
  try {
    const names = await jobApi.getCollectors(serviceId)
    if (!outdated) createCollectors.value = names
  } catch (error) {
    if (!outdated) createCollectorsError.value = triggerErrorMessage(error, t('job.loadCollectorsFailed'))
  } finally {
    if (!outdated) createCollectorsLoading.value = false
  }
})

const rules = computed(() => ({
  service_id: [{ required: true, message: t('job.selectServiceRequired'), trigger: 'change' }],
  type: [{ required: true, message: t('job.selectTypeRequired'), trigger: 'change' }],
  JobPIDs: [{ required: true, message: t('job.pidRequired'), trigger: 'change' }],
  Lens: [{ required: true, message: t('job.lensRequired'), trigger: 'change' }],
  native_id: [{ required: true, pattern: /^[1-9][0-9]*\.[0-9]+$/, message: t('job.nativeIdRequired'), trigger: 'blur' }],
  clusterName: [{ required: true, message: t('job.namespaceRequired'), trigger: 'blur' }],
  clusterTag: [{ required: true, message: t('job.namespaceRequired'), trigger: 'blur' }],
}))

const visibleResponses = computed(() => jobResponses.value.filter(
  node => selectedServiceIds.value.includes(node.service_id),
))
const failedNodes = computed(() => visibleResponses.value.filter(node => node.error))
const allJobs = computed<JobEntry[]>(() => visibleResponses.value.flatMap(node =>
  (node.jobs ?? []).map(job => ({ ...job, service_name: node.service_name, service_id: node.service_id })),
))

// 节点选择相关计算属性
const selectedServices = computed(() => {
  return services.value.filter(s => selectedServiceIds.value.includes(s.id))
})

const filteredServices = computed(() => {
  if (!serviceSearchKeyword.value) {
    return services.value
  }
  const keyword = serviceSearchKeyword.value.toLowerCase()
  return services.value.filter(s => 
    s.name.toLowerCase().includes(keyword) || 
    s.id.toLowerCase().includes(keyword)
  )
})

const filters = ref({
  keyword: '',
  service_id: '',
  subtype: '',
  lenses: [] as string[],
})

watch(
  filters,
  () => {
    currentPage.value = 1
  },
  { deep: true },
)

const pageJobs = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  const end = start + pageSize.value
  return filteredJobs.value.slice(start, end)
})

const subtypes = computed(() => {
  const set = new Set<string>()
  allJobs.value.forEach((j) => {
    if (j.scheduler_type) set.add(j.scheduler_type)
  })
  return Array.from(set)
})

const allLenses = computed(() => {
  const set = new Set<string>()
  allJobs.value.forEach((j) => {
    ;(j.desired_collectors || []).forEach((l: string) => set.add(l))
  })
  return Array.from(set)
})

const filteredJobs = computed(() => {
  const kw = (filters.value.keyword || '').toString().trim().toLowerCase()
  return allJobs.value.filter((job: JobEntry) => {
    if (filters.value.service_id && String(job.service_id) !== String(filters.value.service_id)) {
      return false
    }
    if (filters.value.subtype && job.scheduler_type !== filters.value.subtype) {
      return false
    }
    if (filters.value.lenses && filters.value.lenses.length > 0) {
      const hasLens = (job.desired_collectors || []).some((l: string) =>
        filters.value.lenses.includes(l),
      )
      if (!hasLens) return false
    }
    if (kw) {
      const found =
        (job.service_name || '').toString().toLowerCase().includes(kw) ||
        job.JobID
          .toLowerCase()
          .includes(kw) ||
        job.JobNativeID.toLowerCase().includes(kw) ||
        job.scheduler_type.toLowerCase().includes(kw) ||
        String(job.service_id || '')
          .toLowerCase()
          .includes(kw) ||
        job.pid_identities.some((p) => String(p.pid).toLowerCase().includes(kw)) ||
        (job.desired_collectors || []).some((l) => String(l).toLowerCase().includes(kw))
      if (!found) return false
    }
    return true
  })
})

const handleResize = () => {
  isMobile.value = window.innerWidth <= 768
}

const handlePageChange = () => {
  nextTick(() => {
    document.querySelector('.table-container')?.scrollIntoView({ behavior: 'smooth' })
  })
}

const onSearch = () => {
  currentPage.value = 1
}

const clearFilters = () => {
  filters.value = { keyword: '', service_id: '', subtype: '', lenses: [] }
}

const loadJobsForSelectedServices = async () => {
  if (selectedServiceIds.value.length === 0) {
    ElMessage.warning(t('job.selectNodesFirst'))
    return
  }
  
  loading.value = true
  try {
    jobResponses.value = await jobApi.getJobsByServiceIds(selectedServiceIds.value)
    currentPage.value = 1
  } catch (error) {
    jobResponses.value = []
    ElMessage.error(triggerErrorMessage(error, t('job.loadJobsFailed')))
  } finally {
    loading.value = false
  }
}

const selectAllServices = () => {
  selectedServiceIds.value = services.value.map(s => s.id)
}

const clearSelectedServices = () => {
  selectedServiceIds.value = []
  jobResponses.value = []
}

const removeService = (serviceId: string) => {
  selectedServiceIds.value = selectedServiceIds.value.filter(id => id !== serviceId)
  // 如果移除后没有选中节点，清空作业数据
  if (selectedServiceIds.value.length === 0) {
    jobResponses.value = []
  }
}

const loadServices = async () => {
  try {
    const svcResult = await serviceApi.getServices()
    services.value = Array.isArray(svcResult) ? svcResult : svcResult.services
  } catch (error) {
    console.error('加载服务列表失败:', error)
  }
}

const createJob = async () => {
  if (!await formRef.value.validate().catch(() => false)) return
  const form = createForm.value
  const pids = form.JobPIDs.map(Number)
  if (form.JobPIDs.some(pid => !/^[0-9]+$/.test(String(pid))) ||
      pids.some(pid => !Number.isInteger(pid) || pid < 1 || pid > 2147483647)) {
    ElMessage.error(t('job.pidInvalid'))
    return
  }
  const request: JobCreateRequest = {
    service_id: form.service_id, type: form.type, JobPIDs: pids, Lens: form.Lens,
  }
  if (form.type === 'job.condor') {
    const [clusterId, procId] = form.native_id.split('.').map(Number) as [number, number]
    if (!Number.isSafeInteger(clusterId) || !Number.isSafeInteger(procId)) {
      ElMessage.error(t('job.nativeIdRequired'))
      return
    }
    request.clusterName = form.clusterName
    request.clusterTag = form.clusterTag
    if (form.slots_cgroup_path && !form.slots_cgroup_path.startsWith('/')) {
      ElMessage.error(t('job.condorCgroupInvalid'))
      return
    }
    request.sub_attr = { cluster_id: clusterId, proc_id: procId }
    if (form.starter_pid != null) request.sub_attr.starter_pid = form.starter_pid
    if (form.slots_cgroup_path) request.sub_attr.slots_cgroup_path = form.slots_cgroup_path
  }
  creating.value = true
  try {
    await jobApi.createJob(request)
    ElMessage.success(t('job.createSuccess'))
    showCreateDialog.value = false
    if (!selectedServiceIds.value.includes(request.service_id)) selectedServiceIds.value.push(request.service_id)
    await loadJobsForSelectedServices()
  } catch (error) {
    ElMessage.error(triggerErrorMessage(error, t('job.createFailed')))
  } finally {
    creating.value = false
  }
}

const deleteJob = async (job: JobEntry) => {
  const confirmed = await ElMessageBox.confirm(t('job.confirmDelete', { jobId: job.JobID }), t('common.warning'), {
    confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel'), type: 'warning',
  }).then(() => true, () => false)
  if (!confirmed) return
  try {
    await jobApi.deleteJob(job.JobID, job.service_id)
    ElMessage.success(t('job.deleteSuccess'))
    await loadJobsForSelectedServices()
  } catch (error) {
    ElMessage.error(triggerErrorMessage(error, t('job.deleteFailed')))
  }
}

const resetForm = () => { createForm.value = emptyForm() }

const showCollectionDialog = ref(false)
const collectionJob = ref<JobEntry | null>(null)
const collection = ref<CollectionSelection | null>(null)
const collectionBusy = ref(false)
const collectionError = ref('')
const nextCollectors = ref<string[]>([])
const collectionOptions = ref<string[]>([])
const collectionOptionsError = ref('')

const refreshCollection = async () => {
  const job = collectionJob.value
  if (!job || collectionBusy.value) return
  collectionBusy.value = true
  collectionError.value = ''
  collectionOptionsError.value = ''
  try {
    const [selection, options] = await Promise.allSettled([
      jobApi.getCollection(job.JobID, job.service_id), jobApi.getCollectors(job.service_id),
    ])
    if (selection.status === 'fulfilled') {
      collection.value = selection.value
      nextCollectors.value = [...selection.value.desired_collectors]
    } else {
      collection.value = null
      collectionError.value = triggerErrorMessage(selection.reason, t('job.collectionFailed'))
    }
    if (options.status === 'fulfilled') {
      collectionOptions.value = options.value
    } else {
      collectionOptions.value = []
      collectionOptionsError.value = triggerErrorMessage(options.reason, t('job.loadCollectorsFailed'))
    }
  } finally {
    collectionBusy.value = false
  }
}

const openCollection = async (job: JobEntry) => {
  if (collectionBusy.value) return
  collectionJob.value = job
  collection.value = null
  nextCollectors.value = []
  showCollectionDialog.value = true
  await refreshCollection()
}

const changeCollection = async (action: 'apply' | 'stop' | 'reset') => {
  const job = collectionJob.value
  const selection = collection.value
  if (!job || !selection || collectionBusy.value) return
  collectionBusy.value = true
  collectionError.value = ''
  try {
    if (action === 'stop') {
      const result = await jobApi.stopJob(job.JobID, job.service_id)
      collection.value = await jobApi.getCollection(job.JobID, job.service_id)
      collectionError.value = result.apply_errors.map(error => error.message).join('; ')
    } else {
      const command = action === 'reset'
        ? await jobApi.resetCollection(job.JobID, job.service_id)
        : await jobApi.updateCollection(job.JobID, job.service_id, nextCollectors.value, selection.revision)
      collection.value = command.targets.find(target => target.JobID === job.JobID) ?? null
    }
    nextCollectors.value = [...(collection.value?.desired_collectors ?? [])]
    ElMessage.success(t('job.collectionAccepted'))
    await loadJobsForSelectedServices()
  } catch (error) {
    collectionError.value = triggerErrorMessage(error, t('job.collectionFailed'))
  } finally {
    collectionBusy.value = false
  }
}

onMounted(() => {
  loadServices()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
})
</script>

<style scoped>
.job-manager {
  padding: 4px;
  height: calc(100vh - 100px);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

:deep(.el-card) {
  flex: 1;
  display: flex;
  flex-direction: column;
  margin-bottom: 0;
  min-height: 0;
}

:deep(.el-card__body) {
  padding: 4px;
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

@media (max-width: 768px) {
  .job-manager {
    padding: 2px;
    height: calc(100vh - 50px);
  }

  :deep(.el-card__body) {
    padding: 2px;
  }
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  height: 30px;
  line-height: 30px;
}

.card-title {
  font-size: 15px;
  font-weight: 500;
}

.table-container {
  overflow-x: hidden;
  -webkit-overflow-scrolling: touch;
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow-y: overlay;
}

:deep(.filter-bar) {
  margin-bottom: 4px !important;
  gap: 4px;
  flex-wrap: wrap;
  padding: 0 4px;
  display: flex;
  align-items: center;
  min-height: 32px;
}

.result-count {
  margin-left: auto;
  color: var(--el-text-color-primary);
  font-size: 13px;
  white-space: nowrap;
  line-height: 32px;
}

:deep(.el-table) {
  min-width: 700px;
  font-size: 13px;
}

:deep(.el-table .el-table__row) {
  height: 35px;
}

:deep(.el-table .el-table__header-wrapper) {
  margin-bottom: 0;
}

:deep(.el-table .cell) {
  padding: 2px 4px;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.tag-item {
  margin-right: 0 !important;
}

.radio-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

:deep(.el-pagination) {
  margin-top: 4px;
  padding: 4px;
  justify-content: center;
  height: 32px;
  line-height: 32px;
}

@media (max-width: 768px) {
  .card-title {
    font-size: 13px;
  }

  :deep(.el-table) {
    font-size: 12px;
  }

  :deep(.el-table .cell) {
    padding: 2px 2px;
  }

  :deep(.el-table .el-table__row) {
    height: 32px;
  }

  .tag-list {
    gap: 2px;
  }

  :deep(.el-tag) {
    margin: 0;
  }

  .filter-bar {
    gap: 2px;
  }

  :deep(.el-pagination) {
    font-size: 12px;
  }
}

:deep(.create-dialog) {
  max-width: 95vw;
}

:deep(.create-dialog .el-dialog__body) {
  padding: 20px 10px;
}
</style>
