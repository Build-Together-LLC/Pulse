<template>
  <div class="inline-flex" @click.stop @mousedown.stop>
    <button ref="trigger" type="button" class="trigger" :class="{ on: open }" :disabled="busy"
      :title="assignees.length ? `Assignee: ${assignees.map(label).join(', ')}` : 'Unassigned: click to assign'"
      @click="toggle">
      <template v-if="assignees.length">
        <span class="flex -space-x-1.5">
          <Avatar v-for="a in assignees.slice(0, 3)" :key="a" :name="label(a)" :size="size" />
        </span>
      </template>
      <span v-else class="nobody" :style="{ width: size + 'px', height: size + 'px' }">
        <UserRound class="w-3 h-3" />
      </span>
    </button>

    <Teleport to="body">
      <div v-if="open" ref="menu" class="menu" :style="menuStyle" @click.stop @mousedown.stop>
        <input ref="search" v-model="q" class="search" placeholder="Search people"
          @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)"
          @keydown.enter.prevent="pick(options[active])" @keydown.esc.prevent="close" />
        <div class="list">
          <button v-for="(o, i) in options" :key="o.name || '__none'" type="button" class="opt"
            :class="{ active: i === active, sel: isSelected(o) }" @mouseenter="active = i" @click="pick(o)">
            <span v-if="!o.name" class="nobody" :style="{ width: '22px', height: '22px' }"><UserRound class="w-3 h-3" /></span>
            <Avatar v-else :name="o.full_name || o.name" :size="22" />
            <span class="truncate">{{ o.full_name || o.name }}</span>
          </button>
          <div v-if="options.length === 1 && q" class="empty">No one matches "{{ q }}"</div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onBeforeUnmount } from 'vue'
import { call } from 'frappe-ui'
import Avatar from '@/ui/Avatar.vue'
import { toast } from '@/ui/toast'
import UserRound from '~icons/lucide/user-round'

const props = defineProps({
  taskId: { type: String, required: true },
  assignees: { type: Array, default: () => [] },
  users: { type: Array, default: () => [] },
  size: { type: Number, default: 22 },
})
const emit = defineEmits(['update'])

const MENU_WIDTH = 260
const UNASSIGNED = { name: null, full_name: 'Unassigned' }

const open = ref(false)
const busy = ref(false)
const q = ref('')
const active = ref(0)
const trigger = ref(null)
const menu = ref(null)
const search = ref(null)
const menuStyle = ref({})

const fullNames = computed(() => Object.fromEntries(props.users.map((u) => [u.name, u.full_name || u.name])))
const label = (email) => fullNames.value[email] || (email || '').split('@')[0]

// current assignee first, then everyone else in name order
const options = computed(() => {
  const term = q.value.trim().toLowerCase()
  const people = props.users
    .filter((u) => !term || `${u.full_name || ''} ${u.name}`.toLowerCase().includes(term))
    .sort((a, b) => (props.assignees.includes(b.name) - props.assignees.includes(a.name))
      || (a.full_name || a.name).localeCompare(b.full_name || b.name))
  return [UNASSIGNED, ...people]
})
const isSelected = (o) => (o.name ? props.assignees.includes(o.name) : !props.assignees.length)

function place() {
  const r = trigger.value.getBoundingClientRect()
  const left = Math.max(8, Math.min(r.right - MENU_WIDTH, window.innerWidth - MENU_WIDTH - 8))
  const below = window.innerHeight - r.bottom
  menuStyle.value = below > 320 || below > r.top
    ? { left: `${left}px`, top: `${r.bottom + 6}px` }
    : { left: `${left}px`, bottom: `${window.innerHeight - r.top + 6}px` }
}

function onOutside(e) {
  if (!menu.value?.contains(e.target) && !trigger.value?.contains(e.target)) close()
}

async function toggle() {
  if (open.value) return close()
  q.value = ''
  place()
  open.value = true
  active.value = Math.max(0, options.value.findIndex(isSelected))
  document.addEventListener('mousedown', onOutside, true)
  window.addEventListener('resize', close)
  window.addEventListener('scroll', close, true)
  await nextTick()
  search.value?.focus()
}

function close() {
  open.value = false
  document.removeEventListener('mousedown', onOutside, true)
  window.removeEventListener('resize', close)
  window.removeEventListener('scroll', close, true)
}

function move(step) {
  const n = options.value.length
  active.value = (active.value + step + n) % n
}

async function pick(o) {
  if (!o) return
  close()
  if (isSelected(o) && (o.name ? props.assignees.length === 1 : true)) return
  busy.value = true
  try {
    const r = await call('pulse.api.spa.set_assignee', { task: props.taskId, user: o.name || '' })
    emit('update', r.assignees)
    toast.success(o.name ? `Assigned to ${o.full_name || o.name}` : 'Unassigned')
  } catch (e) {
    toast.error(String(e?.messages?.[0] || 'Assignment not allowed').replace(/<[^>]+>/g, ''))
  } finally {
    busy.value = false
  }
}

onBeforeUnmount(close)
</script>

<style scoped>
.trigger { display: inline-flex; align-items: center; border-radius: 999px; padding: 1px; outline: none; transition: box-shadow 0.12s; }
.trigger:hover:not(:disabled), .trigger.on { box-shadow: 0 0 0 2px var(--accent); }
.trigger:disabled { opacity: 0.6; }
.nobody { display: inline-grid; place-items: center; border-radius: 999px; border: 1px dashed var(--border); color: var(--muted); background: var(--surface-2); }

.menu {
  position: fixed; z-index: 60; width: 260px; padding: 6px;
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.28);
}
.search {
  width: 100%; background: var(--surface); border: 1px solid var(--accent); color: var(--text);
  font-size: 13px; border-radius: 7px; padding: 7px 9px; outline: none; margin-bottom: 4px;
}
.list { max-height: 280px; overflow-y: auto; }
.opt {
  width: 100%; display: flex; align-items: center; gap: 10px; text-align: left;
  font-size: 13px; color: var(--text); padding: 7px 8px; border-radius: 6px;
  border-left: 2px solid transparent;
}
.opt.active { background: var(--surface-2); }
.opt.sel { border-left-color: var(--accent); }
.empty { font-size: 12px; color: var(--faint); padding: 8px; }
</style>
