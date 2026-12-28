<template>
  <transition name="slide">
    <div v-if="taskId" class="fixed inset-0 z-40 flex justify-end" @click.self="$emit('close')">
      <div class="absolute inset-0 bg-black/40" />
      <aside class="relative w-[460px] max-w-full h-full bg-surface text-app border-l border-app shadow-2xl overflow-y-auto">
        <div v-if="task" class="p-5">
          <div class="flex items-center justify-between">
            <span class="text-xs font-mono px-2 py-0.5 rounded bg-surface-2 text-accent">{{ task.issue_key || task.name }}</span>
            <button class="text-muted hover:text-app" @click="$emit('close')">Close</button>
          </div>

          <input v-model="task.subject" @change="save('subject', task.subject)"
            class="mt-2 w-full text-lg font-semibold bg-transparent outline-none border-b border-transparent focus:border-app" />

          <div class="grid grid-cols-2 gap-3 mt-4 text-sm">
            <label class="block">
              <span class="text-xs text-muted">Type</span>
              <select v-model="task.task_type" @change="save('task_type', task.task_type)" class="field">
                <option v-for="t in issueTypes" :key="t" :value="t">{{ t }}</option>
              </select>
            </label>
            <label class="block">
              <span class="text-xs text-muted">Priority</span>
              <select v-model="task.priority" @change="save('priority', task.priority)" class="field">
                <option>Low</option><option>Medium</option><option>High</option><option>Critical</option>
              </select>
            </label>
            <label class="block">
              <span class="text-xs text-muted">Due date</span>
              <input type="date" v-model="task.exp_end_date" @change="save('exp_end_date', task.exp_end_date)" class="field" />
            </label>
          </div>

          <!-- Epic + Release -->
          <div class="grid grid-cols-2 gap-3 mt-3 text-sm">
            <label class="block">
              <span class="text-xs text-muted">Epic</span>
              <select v-model="task.pulse_epic" @change="save('pulse_epic', task.pulse_epic)" class="field">
                <option :value="null">— none —</option>
                <option v-for="e in epics" :key="e.name" :value="e.name">
                  {{ e.issue_key ? e.issue_key + ' · ' : '' }}{{ e.subject }}
                </option>
              </select>
            </label>
            <label class="block">
              <span class="text-xs text-muted">Release</span>
              <input v-model="task.pulse_release" list="pulse-releases" placeholder="e.g. v1.2"
                @change="save('pulse_release', task.pulse_release)" class="field" />
              <datalist id="pulse-releases">
                <option v-for="r in releases" :key="r.release_name" :value="r.release_name" />
              </datalist>
            </label>
          </div>

          <div class="mt-4">
            <span class="text-xs text-muted">Description</span>
            <textarea v-model="task.description" @change="save('description', task.description)" rows="3" class="field" />
          </div>

          <!-- Assignees -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1">Assignees</div>
            <div class="flex flex-wrap items-center gap-1.5">
              <span v-for="a in task.assignees" :key="a" class="flex items-center gap-1 pill text-xs pl-2 pr-1 py-0.5">
                {{ a.replace(/@.*/, '') }}
                <button @click="unassign(a)" class="hover:opacity-70">x</button>
              </span>
              <select @change="assign($event)" class="text-xs border border-app bg-surface-2 text-app rounded-md px-1.5 py-1">
                <option value="">+ assign</option>
                <option v-for="u in assignable" :key="u.name" :value="u.name">{{ u.full_name || u.name }}</option>
              </select>
            </div>
          </div>

          <!-- Time tracked -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1.5 flex items-center justify-between">
              <span>Time tracked</span>
              <span v-if="editingTime" class="inline-flex items-center gap-1">
                <input ref="timeInput" v-model="timeDraft" type="number" min="0" step="0.25" inputmode="decimal"
                  class="time-in mono" :disabled="savingTime"
                  @keydown.enter.prevent="saveTime" @keydown.esc.prevent="editingTime = false" @blur="saveTime" />
                <span class="mono text-app">h</span>
              </span>
              <button v-else type="button" class="time-val mono" title="Click to enter the hours by hand" @click="startTimeEdit">
                {{ timeTracked.toFixed(2) }} h <Pencil class="w-3 h-3" />
              </button>
            </div>
            <div class="text-[11px] text-faint leading-snug">Click the hours to enter them by hand.</div>
            <div v-if="timeEntries.length" class="text-[11px] text-muted mt-2 mb-0.5">
              Synced from <b>Super Productivity</b> · <span class="mono">{{ timeTotal.toFixed(2) }} h</span>
            </div>
            <div v-for="e in timeEntries" :key="e.name" class="flex items-center gap-2 py-0.5 text-xs">
              <span class="text-faint w-20">{{ e.date }}</span>
              <span class="mono" :class="{ 'text-muted': Number(e.hours) < 0 }">{{ Number(e.hours).toFixed(2) }} h</span>
              <span class="text-faint w-20 truncate">{{ (e.user || '').split('@')[0] }}</span>
              <span class="text-muted truncate flex-1">{{ e.description || '' }}</span>
            </div>

          </div>

          <!-- Attachments -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1.5 flex items-center justify-between">
              <span>Attachments</span>
              <label class="btn cursor-pointer">
                <input type="file" class="hidden" @change="uploadFile" :disabled="uploading" />
                {{ uploading ? 'Uploading…' : 'Attach' }}
              </label>
            </div>
            <div v-for="f in attachments" :key="f.name" class="flex items-center gap-2 py-0.5 text-sm">
              <Paperclip class="w-3.5 h-3.5 text-faint shrink-0" />
              <a :href="f.file_url" target="_blank" class="truncate flex-1 hover:underline" style="color:var(--accent)">{{ f.file_name }}</a>
              <span class="text-[10px] text-faint">{{ fmtSize(f.file_size) }}</span>
              <button class="text-faint hover:text-app" @click="removeAttachment(f.name)"><X class="w-3 h-3" /></button>
            </div>
            <div v-if="!attachments.length" class="text-xs text-faint py-1">No files attached.</div>
          </div>

          <!-- Parent -->
          <div v-if="task.parent" class="mt-4 text-xs">
            <span class="text-muted">Parent: </span>
            <span class="mono text-accent">{{ task.parent.issue_key }}</span>
            <span class="text-muted"> · {{ task.parent.subject }}</span>
          </div>

          <!-- Sub-tasks -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1.5 flex items-center justify-between">
              <span>Sub-tasks</span>
              <span v-if="task.subtasks.length" class="text-faint">{{ doneSubs }}/{{ task.subtasks.length }} done</span>
            </div>
            <div v-if="task.subtasks.length" class="h-1 rounded-full bg-surface-2 mb-2 overflow-hidden">
              <div class="h-full rounded-full" :style="{ width: subPct + '%', background: 'var(--term-green)' }" />
            </div>
            <div v-for="s in task.subtasks" :key="s.name" class="flex items-center gap-2 py-1 cursor-pointer group" @click="$emit('open', s.name)">
              <span class="mono text-[10px] text-faint">{{ s.issue_key }}</span>
              <span class="text-sm flex-1 truncate" :class="s.status === 'Completed' ? 'line-through text-muted' : ''">{{ s.subject }}</span>
              <StatusPill :value="s.status" />
            </div>
            <div class="flex gap-2 mt-1.5">
              <input v-model="newSub" @keyup.enter="addSub" placeholder="Add sub-task…" class="field flex-1" />
              <button class="btn" @click="addSub">Add</button>
            </div>
          </div>

          <!-- Dependencies -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1.5">Blocked by</div>
            <div v-for="b in task.blocked_by" :key="b.dep" class="flex items-center gap-2 py-1">
              <span class="mono text-[10px] text-faint">{{ b.issue_key }}</span>
              <span class="text-sm flex-1 truncate">{{ b.subject }}</span>
              <StatusPill :value="b.status" />
              <button class="text-faint hover:text-app" @click="removeDep(b.dep)"><X class="w-3 h-3" /></button>
            </div>
            <div class="relative mt-1.5">
              <input v-model="depQ" @input="searchDeps" placeholder="Add a blocker (search tasks)…" class="field w-full" />
              <div v-if="depResults.length" class="absolute z-10 left-0 right-0 mt-1 rounded-md border border-app bg-surface shadow-app max-h-44 overflow-y-auto">
                <button v-for="r in depResults" :key="r.name" class="w-full text-left px-2.5 py-1.5 hover-app text-sm flex items-center gap-2" @click="addDep(r)">
                  <span class="mono text-[10px] text-faint">{{ r.issue_key }}</span><span class="truncate">{{ r.subject }}</span>
                </button>
              </div>
            </div>
          </div>

          <!-- Checklist -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1">Checklist</div>
            <div v-for="c in task.checklist" :key="c.name" class="flex items-center gap-2 py-0.5">
              <input type="checkbox" :checked="c.is_done" @change="toggleCheck(c)" />
              <span :class="c.is_done ? 'line-through text-muted' : ''" class="text-sm">{{ c.item }}</span>
            </div>
            <div class="flex gap-2 mt-1">
              <input v-model="newCheck" @keyup.enter="addCheck" placeholder="Add item..." class="field flex-1" />
              <button class="btn" @click="addCheck">Add</button>
            </div>
          </div>

          <!-- Comments -->
          <div class="mt-5">
            <div class="text-xs text-muted mb-1">Comments</div>
            <div v-for="c in task.comments" :key="c.name" class="text-sm border-l-2 border-app pl-2 py-1">
              <div class="text-app">{{ c.comment_text }}</div>
              <div class="text-[10px] text-muted">{{ c.owner }}</div>
            </div>
            <div class="flex gap-2 mt-1">
              <input v-model="newComment" @keyup.enter="postComment" placeholder="Write a comment..." class="field flex-1" />
              <button class="btn" @click="postComment">Send</button>
            </div>
          </div>
        </div>
        <div v-else class="p-10 text-center text-muted">Loading...</div>
      </aside>
    </div>
  </transition>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { call } from 'frappe-ui'
import { toast } from '@/ui/toast'
import StatusPill from '@/ui/StatusPill.vue'
import X from '~icons/lucide/x'
import Pencil from '~icons/lucide/pencil'
import Paperclip from '~icons/lucide/paperclip'

const props = defineProps({ taskId: { type: String, default: null } })
const emit = defineEmits(['close', 'changed', 'open'])

const task = ref(null)
const assignable = ref([])
const issueTypes = ref([])
const newCheck = ref('')
const newComment = ref('')
const newSub = ref('')
const depQ = ref('')
const depResults = ref([])
const timeEntries = ref([])
const attachments = ref([])
const uploading = ref(false)
const epics = ref([])
const releases = ref([])

const doneSubs = computed(() => (task.value?.subtasks || []).filter((s) => s.status === 'Completed').length)
const subPct = computed(() => task.value?.subtasks?.length ? Math.round((doneSubs.value / task.value.subtasks.length) * 100) : 0)
const timeTotal = computed(() => timeEntries.value.reduce((s, e) => s + Number(e.hours || 0), 0))
const timeTracked = computed(() => Number(task.value?.time_tracked || 0))

const editingTime = ref(false)
const savingTime = ref(false)
const timeDraft = ref('')
const timeInput = ref(null)
async function startTimeEdit() {
  timeDraft.value = timeTracked.value ? String(Number(timeTracked.value.toFixed(2))) : ''
  editingTime.value = true
  await nextTick()
  timeInput.value?.focus()
  timeInput.value?.select()
}
async function saveTime() {
  if (!editingTime.value || savingTime.value) return
  const hours = timeDraft.value === '' ? 0 : Number(timeDraft.value)
  if (!Number.isFinite(hours) || hours < 0) { toast.error('Enter the hours as a number, for example 1.5'); return }
  if (Math.abs(hours - timeTracked.value) < 0.005) { editingTime.value = false; return }
  savingTime.value = true
  try {
    const r = await call('pulse.api.time.set_task_time', { task: props.taskId, hours })
    task.value.time_tracked = r.time_tracked
    toast.success(`Time set to ${hours.toFixed(2)} h`)
    emit('changed')
    editingTime.value = false
  } catch (e) {
    toast.error(String(e?.messages?.[0] || 'Could not save the time').replace(/<[^>]+>/g, ''))
  } finally {
    savingTime.value = false
  }
}

async function loadTime(id) {
  timeEntries.value = await call('pulse.api.time.get_task_time_detail', { task: id }).catch(() => [])
}
async function loadAttachments(id) {
  attachments.value = await call('pulse.api.spa.list_attachments', { task: id }).catch(() => [])
}
async function uploadFile(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file, file.name)
    fd.append('doctype', 'Task')
    fd.append('docname', props.taskId)
    fd.append('is_private', '1')
    const res = await fetch('/api/method/upload_file', {
      method: 'POST',
      headers: { 'X-Frappe-CSRF-Token': window.csrf_token || '' },
      body: fd,
    })
    if (!res.ok) throw new Error('HTTP ' + res.status)
    await loadAttachments(props.taskId)
    toast.success('File attached')
  } catch (err) { toast.error('Upload failed') }
  finally { uploading.value = false }
}
async function removeAttachment(name) {
  await call('pulse.api.spa.delete_attachment', { name }).catch(() => {})
  await loadAttachments(props.taskId)
}
function fmtSize(b) {
  if (!b) return ''
  if (b < 1024) return b + ' B'
  if (b < 1048576) return (b / 1024).toFixed(0) + ' KB'
  return (b / 1048576).toFixed(1) + ' MB'
}

watch(() => props.taskId, async (id) => {
  task.value = null
  editingTime.value = false
  if (!id) return
  const [t, users, types] = await Promise.all([
    call('pulse.api.spa.get_task', { task: id }),
    assignable.value.length ? Promise.resolve(assignable.value) : call('pulse.api.spa.get_assignable_users'),
    issueTypes.value.length ? Promise.resolve(issueTypes.value)
      : call('frappe.client.get_list', { doctype: 'Task Type', fields: ['name'], limit_page_length: 0 }).then(r => r.map(x => x.name)),
  ])
  task.value = t
  assignable.value = users
  issueTypes.value = types
  loadTime(id)
  loadAttachments(id)
  // epic choices are project-scoped; releases are free-text suggestions
  epics.value = await call('pulse.api.planning.epic_options', { project: t.project }).catch(() => [])
  releases.value = await call('pulse.api.planning.list_releases').catch(() => [])
})

async function save(field, value) {
  try {
    await call('pulse.api.spa.update_task', { task: props.taskId, [field]: value })
    toast.success('Saved')
    emit('changed')
  } catch (e) { toast.error('Could not save changes') }
}
async function assign(e) {
  const user = e.target.value
  e.target.value = ''
  if (!user) return
  try {
    const r = await call('pulse.api.spa.assign_task', { task: props.taskId, user })
    task.value.assignees = r.assignees
    toast.success(`Assigned ${user.split('@')[0]}`)
    emit('changed')
  } catch (e2) { toast.error(e2?.messages?.[0] || 'Assignment not allowed') }
}
async function unassign(user) {
  const r = await call('pulse.api.spa.unassign_task', { task: props.taskId, user })
  task.value.assignees = r.assignees
  emit('changed')
}
async function addCheck() {
  if (!newCheck.value) return
  const r = await call('pulse.api.spa.add_checklist_item', { task: props.taskId, item: newCheck.value })
  task.value.checklist.push(r)
  newCheck.value = ''
}
async function toggleCheck(c) {
  await call('pulse.api.spa.toggle_checklist_item', { name: c.name, is_done: c.is_done ? 0 : 1 })
  c.is_done = c.is_done ? 0 : 1
}
async function postComment() {
  if (!newComment.value) return
  const r = await call('pulse.api.spa.add_comment', { task: props.taskId, text: newComment.value })
  task.value.comments.push(r)
  newComment.value = ''
}
async function addSub() {
  if (!newSub.value.trim()) return
  const s = await call('pulse.api.spa.add_subtask', { parent: props.taskId, subject: newSub.value.trim() })
  task.value.subtasks.push(s)
  newSub.value = ''
  toast.success(`Sub-task ${s.issue_key} added`)
  emit('changed')
}
let depTimer
function searchDeps() {
  clearTimeout(depTimer)
  depTimer = setTimeout(async () => {
    if (!depQ.value.trim()) { depResults.value = []; return }
    depResults.value = await call('pulse.api.spa.search_tasks', { q: depQ.value.trim(), exclude: props.taskId }).catch(() => [])
  }, 220)
}
async function addDep(r) {
  depQ.value = ''; depResults.value = []
  await call('pulse.api.spa.add_dependency', { task: props.taskId, depends_on: r.name })
  task.value.blocked_by.push({ dep: 'new', task: r.name, issue_key: r.issue_key, subject: r.subject, status: '' })
  toast.success(`Now blocked by ${r.issue_key}`)
  emit('changed')
}
async function removeDep(dep) {
  await call('pulse.api.spa.remove_dependency', { name: dep })
  task.value.blocked_by = task.value.blocked_by.filter((b) => b.dep !== dep)
}
</script>

<style scoped>
.field { width: 100%; margin-top: 0.125rem; font-size: 0.875rem; border: 1px solid var(--border); border-radius: 0.375rem; padding: 0.25rem 0.5rem; outline: none; background: var(--surface-2); color: var(--text); }
.field:focus { border-color: var(--accent); }
.btn { font-size: 0.8125rem; padding: 0.35rem 0.85rem; border-radius: 999px; background: var(--accent); color: var(--on-accent); font-weight: 600; }
.btn:hover { filter: brightness(1.06); }
.slide-enter-active, .slide-leave-active { transition: opacity 0.15s; }
.slide-enter-from, .slide-leave-to { opacity: 0; }
.time-val { display: inline-flex; align-items: center; gap: 5px; color: var(--text); border-radius: 6px; padding: 2px 6px; margin-right: -6px; }
.time-val :deep(svg) { color: var(--faint); }
.time-val:hover { background: var(--surface-2); }
.time-val:hover :deep(svg) { color: var(--accent); }
.time-in { width: 84px; text-align: right; font-size: 12px; background: var(--surface-2); border: 1px solid var(--accent); color: var(--text); border-radius: 6px; padding: 3px 6px; outline: none; }
</style>
