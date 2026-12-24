<template>
  <div class="h-full flex flex-col">
    <!-- Header -->
    <div class="px-6 pt-5 pb-3 border-b border-soft">
      <div class="flex items-center justify-between gap-3">
        <div class="flex items-baseline gap-2.5">
          <h1 class="text-2xl font-bold">Tasks</h1>
          <span class="text-xs text-faint tnum">{{ visible.length }} of {{ tasks.length }}</span>
        </div>
        <button @click="openCreate({ project: filters.project || null })" class="btn-primary">
          <Plus class="w-3.5 h-3.5" /> New task
        </button>
      </div>

      <!-- Filter bar -->
      <div class="flex flex-wrap items-center gap-2 mt-3">
        <div class="relative">
          <Search class="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
          <input v-model="filters.q" placeholder="Search tasks" class="ctl pl-8 w-52" />
        </div>
        <select v-model="filters.customer" @change="onCustomerFilter" class="ctl">
          <option value="">All customers</option>
          <option v-for="c in customers" :key="c" :value="c">{{ c }}</option>
        </select>
        <select v-model="filters.project" @change="filters.sprint = ''" class="ctl">
          <option value="">All projects</option>
          <option v-for="p in filterProjects" :key="p.name" :value="p.name">{{ projectLabel(p.name) }}</option>
        </select>
        <select v-model="filters.sprint" class="ctl">
          <option value="">All sprints</option>
          <option :value="NO_SPRINT">No sprint</option>
          <option v-for="s in filterSprints" :key="s.name" :value="s.name">{{ sprintLabel(s) }}</option>
        </select>
        <select v-model="filters.state" class="ctl">
          <option value="">All states</option>
          <option v-for="s in STATES" :key="s">{{ s }}</option>
        </select>
        <select v-model="filters.priority" class="ctl">
          <option value="">All priority</option>
          <option>Urgent</option><option>High</option><option>Medium</option><option>Low</option>
        </select>
        <button v-if="hasFilters" @click="clearFilters" class="text-xs text-faint hover:text-app px-2 py-1.5 inline-flex items-center gap-1">
          <X class="w-3 h-3" />Clear
        </button>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="px-6 py-4 space-y-2">
      <div v-for="n in 8" :key="n" class="card-surface p-3"><Skeleton width="60%" height="12px" /></div>
    </div>

    <!-- List -->
    <div v-else class="flex-1 overflow-auto px-6 py-3">
      <table class="w-full text-[13px]">
        <thead>
          <tr class="text-left text-[11px] uppercase tracking-wide text-faint">
            <th class="py-2 pr-3 font-medium w-20">Key</th>
            <th class="py-2 pr-3 font-medium">Subject</th>
            <th class="py-2 pr-3 font-medium w-48">Project</th>
            <th class="py-2 pr-3 font-medium w-56">Sprint</th>
            <th class="py-2 pr-3 font-medium w-28">State</th>
            <th class="py-2 pr-3 font-medium w-12">Prio</th>
            <th class="py-2 font-medium w-24">Due</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in visible" :key="t.name" class="border-t border-soft hover-app">
            <td class="py-1.5 pr-3 mono text-[11px] text-faint cursor-pointer" @click="openId = t.name">{{ t.issue_key || t.name }}</td>
            <td class="py-1.5 pr-3 cursor-pointer" @click="openId = t.name">
              <div class="flex items-center gap-2 min-w-0">
                <TypeTag :value="t.task_type" />
                <span class="truncate">{{ t.subject }}</span>
              </div>
            </td>
            <td class="py-1.5 pr-3">
              <select :value="t.project || ''" @change="setProject(t, $event.target.value)" :disabled="saving[t.name]"
                :title="projectLabel(t.project)" class="cell" :class="{ empty: !t.project }">
                <option value="" disabled>Select project</option>
                <option v-for="p in projects" :key="p.name" :value="p.name">{{ p.project_name || p.name }}</option>
              </select>
            </td>
            <td class="py-1.5 pr-3">
              <select :value="t.pulse_sprint || ''" @change="setSprint(t, $event.target.value)"
                :disabled="saving[t.name] || !t.project" class="cell" :class="{ empty: !t.pulse_sprint }">
                <option value="">{{ t.project ? 'No sprint' : 'Pick a project first' }}</option>
                <option v-for="s in sprintOptions(t)" :key="s.name" :value="s.name">{{ sprintLabel(s) }}</option>
              </select>
            </td>
            <td class="py-1.5 pr-3"><StatusPill :value="t.workflow_state || t.status" /></td>
            <td class="py-1.5 pr-3"><PriorityDot :value="t.priority" /></td>
            <td class="py-1.5 text-xs text-muted tnum">{{ t.exp_end_date || '' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="!visible.length" class="py-16 text-center text-faint">
        {{ tasks.length ? 'No tasks match these filters.' : 'No tasks yet.' }}
      </div>
    </div>

    <TaskDrawer :task-id="openId" @close="openId = null" @changed="load" @open="openId = $event" />
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { call } from 'frappe-ui'
import TaskDrawer from '@/components/TaskDrawer.vue'
import StatusPill from '@/ui/StatusPill.vue'
import PriorityDot from '@/ui/PriorityDot.vue'
import TypeTag from '@/ui/TypeTag.vue'
import Skeleton from '@/ui/Skeleton.vue'
import { toast } from '@/ui/toast'
import { openCreate, createState } from '@/ui/create'
import Search from '~icons/lucide/search'
import Plus from '~icons/lucide/plus'
import X from '~icons/lucide/x'

const NO_SPRINT = '__none__'
const STATES = ['Backlog', 'To Do', 'In Progress', 'In Review', 'Done', 'Cancelled']

const route = useRoute()
const loading = ref(true)
const tasks = ref([])
const projects = ref([])
const sprints = ref([])
const openId = ref(null)
const saving = reactive({})
const filters = reactive({
  q: '', customer: '', project: route.query.project || '', sprint: route.query.sprint || '',
  state: '', priority: '',
})

const projectByName = computed(() => Object.fromEntries(projects.value.map((p) => [p.name, p])))
const sprintByName = computed(() => Object.fromEntries(sprints.value.map((s) => [s.name, s])))
const customers = computed(() => [...new Set(projects.value.map((p) => p.customer).filter(Boolean))].sort())
const filterProjects = computed(() =>
  filters.customer ? projects.value.filter((p) => p.customer === filters.customer) : projects.value)
const filterSprints = computed(() => {
  const allowed = new Set(filterProjects.value.map((p) => p.name))
  return sprints.value.filter((s) => (filters.project ? s.project === filters.project : allowed.has(s.project)))
})

const hasFilters = computed(() => Object.values(filters).some(Boolean))
function clearFilters() { Object.keys(filters).forEach((k) => { filters[k] = '' }) }
function onCustomerFilter() {
  if (filters.project && projectByName.value[filters.project]?.customer !== filters.customer) filters.project = ''
  filters.sprint = ''
}

const visible = computed(() => {
  const q = filters.q.trim().toLowerCase()
  return tasks.value.filter((t) => {
    if (q && !`${t.issue_key || ''} ${t.subject || ''}`.toLowerCase().includes(q)) return false
    if (filters.customer && projectByName.value[t.project]?.customer !== filters.customer) return false
    if (filters.project && t.project !== filters.project) return false
    if (filters.sprint === NO_SPRINT && t.pulse_sprint) return false
    if (filters.sprint && filters.sprint !== NO_SPRINT && t.pulse_sprint !== filters.sprint) return false
    if (filters.state && (t.workflow_state || '') !== filters.state) return false
    if (filters.priority && t.priority !== filters.priority) return false
    return true
  })
})

function projectLabel(name) {
  const p = projectByName.value[name]
  if (!p) return name
  return p.project_name && p.project_name !== p.name ? `${p.project_name} (${p.name})` : p.name
}
function sprintLabel(s) { return `${s.sprint_name || s.name} · ${s.status}` }

// Sprints a task can move into: its project's open sprints, plus its current one.
function sprintOptions(t) {
  return sprints.value.filter((s) =>
    s.project === t.project && (s.status !== 'Completed' || s.name === t.pulse_sprint))
}

function errorText(e, fallback) {
  const raw = e?.messages?.[0] || e?.message || fallback
  return String(raw).replace(/<[^>]+>/g, '')
}

async function setProject(t, project) {
  if (!project || project === t.project) return
  saving[t.name] = true
  try {
    await call('pulse.api.spa.update_task', { task: t.name, project })
    t.project = project
    // the server drops a sprint that belongs to the old project
    if (t.pulse_sprint && sprintByName.value[t.pulse_sprint]?.project !== project) t.pulse_sprint = null
    toast.success(`${t.issue_key || t.name} moved to ${projectLabel(project)}`)
  } catch (e) {
    toast.error(errorText(e, 'Could not change project'))
  } finally {
    saving[t.name] = false
  }
}

async function setSprint(t, sprint) {
  const value = sprint || null
  if (value === (t.pulse_sprint || null)) return
  saving[t.name] = true
  try {
    await call('pulse.api.spa.update_task', { task: t.name, pulse_sprint: value || '' })
    t.pulse_sprint = value
    toast.success(value ? `${t.issue_key || t.name} added to ${sprintByName.value[value]?.sprint_name || value}`
                        : `${t.issue_key || t.name} removed from its sprint`)
  } catch (e) {
    toast.error(errorText(e, 'Could not change sprint'))
  } finally {
    saving[t.name] = false
  }
}

async function load() {
  const [taskRows, projectRows, sprintRows] = await Promise.all([
    call('frappe.client.get_list', {
      doctype: 'Task',
      fields: ['name', 'issue_key', 'subject', 'project', 'pulse_sprint', 'workflow_state', 'status',
               'priority', 'type as task_type', 'exp_end_date'],
      order_by: 'modified desc', limit_page_length: 0,
    }).catch(() => []),
    call('frappe.client.get_list', {
      doctype: 'Project', fields: ['name', 'project_name', 'customer'],
      order_by: 'project_name asc', limit_page_length: 0,
    }).catch(() => []),
    call('frappe.client.get_list', {
      doctype: 'Pulse Sprint', fields: ['name', 'sprint_name', 'project', 'status', 'start_date'],
      order_by: 'start_date desc', limit_page_length: 0,
    }).catch(() => []),
  ])
  tasks.value = taskRows
  projects.value = projectRows
  sprints.value = sprintRows
  loading.value = false
}

watch(() => createState.created, load)
onMounted(load)
</script>

<style scoped>
.ctl { background: var(--surface); border: 1px solid var(--border); color: var(--text); font-size: 12px; border-radius: 9px; padding: 7px 10px; outline: none; }
.ctl:focus { border-color: var(--accent); }

/* in-row picker: reads as text until hovered, same control once engaged */
.cell {
  width: 100%; background: transparent; border: 1px solid transparent; color: var(--text);
  font-size: 12.5px; border-radius: 7px; padding: 4px 8px; outline: none; cursor: pointer;
  transition: border-color 0.12s, background 0.12s;
}
.cell:hover:not(:disabled) { border-color: var(--border); background: var(--surface); }
.cell:focus { border-color: var(--accent); background: var(--surface); }
.cell.empty { color: var(--faint); }
.cell:disabled { cursor: default; opacity: 0.6; }

select option { background: var(--surface); color: var(--text); }
</style>
