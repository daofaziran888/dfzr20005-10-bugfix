<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate()">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <section v-if="moduleIntents.length" class="intent-panel" data-testid="intent-panel">
      <h3 class="panel-title">登记意图核对（{{ meta.name }}）</h3>
      <article
        v-for="intent in moduleIntents"
        :key="intent.intentId"
        class="intent-card"
        :data-testid="`intent-${intent.intentId}`"
      >
        <div class="intent-head">
          <strong>{{ intent.summary }}</strong>
          <span class="tag" :class="{ warn: intent.state !== 'done' }" :data-testid="`intent-state-${intent.intentId}`">
            {{ intent.state === 'done' ? '已生效' : '未拿到回执' }}
          </span>
        </div>
        <p class="intent-meta">
          登记人：{{ intent.operator }}
          <template v-if="intent.owner">｜确认负责人：{{ intent.owner }}</template>
          <template v-if="intent.entryId">｜单据 #{{ intent.entryId }}</template>
        </p>
        <p v-if="intent.note" class="intent-note" :data-testid="`intent-note-${intent.intentId}`">{{ intent.note }}</p>
        <p class="intent-token">交接凭据：<code :data-testid="`intent-token-${intent.intentId}`">{{ intent.token }}</code></p>
        <div class="intent-actions">
          <button
            v-if="intent.state === 'pending'"
            class="link"
            type="button"
            :data-testid="`retry-${intent.intentId}`"
            @click="retryIntent(intent)"
          >
            重试
          </button>
          <button class="link" type="button" :data-testid="`receipt-${intent.intentId}`" @click="checkReceipt(intent)">
            查询回执
          </button>
          <button class="link" type="button" :data-testid="`handover-${intent.intentId}`" @click="toggleClaim(intent)">
            接班办理
          </button>
          <button class="link" type="button" :data-testid="`drop-${intent.intentId}`" @click="dropIntent(intent)">
            清除
          </button>
        </div>
        <div v-if="claimingId === intent.intentId" class="claim-form" :data-testid="`claim-${intent.intentId}`">
          <input v-model="claimOperator" placeholder="接班人值班员" data-testid="claim-operator" />
          <input v-model="claimToken" placeholder="交接凭据" data-testid="claim-token" />
          <button class="btn primary" type="button" data-testid="claim-submit" @click="claimIntent(intent)">
            确认接班
          </button>
        </div>
      </article>
    </section>

    <section v-if="sources" class="sources-panel" data-testid="sources-panel">
      <h3 class="panel-title">可领来源（{{ sources.entity }}）</h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>编号</th>
            <th v-for="column in sourceColumns" :key="column">{{ column }}</th>
            <th>状态</th>
            <th>已关联</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in sources.items" :key="item.id" :data-testid="`source-${item.id}`">
            <td>#{{ item.id }}</td>
            <td v-for="column in sourceColumns" :key="column">{{ item[column] ?? '—' }}</td>
            <td>{{ item.status }}</td>
            <td>{{ item.linked_filters.length ? `过滤单 ${item.linked_filters.join('、')}` : '—' }}</td>
            <td>
              <button class="link" type="button" :data-testid="`pick-source-${item.id}`" @click="pickSource(item)">
                选用
              </button>
              <span v-if="item.claimable" class="tag">可领</span>
              <span v-else-if="item.status !== '已确认'" class="tag warn">等料</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>
            {{ row.status }}
            <span
              v-if="sourceHint(row)"
              class="tag"
              :class="{ warn: sourceHint(row) !== '来源已确认' }"
              :data-testid="`hint-${row.id}`"
            >
              {{ sourceHint(row) }}
            </span>
          </td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  fetchReceipt,
  listEntries,
  listSources,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import { currentOperator } from '@/data/operator'
import {
  newIntent,
  pendingIntents,
  removeIntent,
  updateIntent,
  type PendingIntent,
} from '@/data/pendingIntents'
import type { EntryRow, Receipt, SourceItem, SourcesResult } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
// meta 跟随当前地址实时取：切页后表格、登记、查询都落在本模块上
const meta = computed(() => moduleMeta(props.moduleKey))
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = computed(() => meta.value.fields.slice(0, 3))
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const sources = ref<SourcesResult | null>(null)
const claimingId = ref<string | null>(null)
const claimOperator = ref('')
const claimToken = ref('')

// 本次登记弹窗对应的意图：首次提交时生成，重试复用同一个，保证幂等
let activeIntent: PendingIntent | null = null
// 在途请求序号：旧页/旧查询的回包不得覆盖当前模块的表格
let listSeq = 0

const stats = computed(() => [
  { label: meta.value.metrics[0], value: total.value },
  { label: meta.value.metrics[1], value: rows.value.filter((row) => row.status === meta.value.statuses[1]).length },
  {
    label: meta.value.metrics[2],
    value: rows.value.filter((row) => row.status === meta.value.statuses[meta.value.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.value.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)
const moduleIntents = computed(() =>
  pendingIntents.filter((item) => item.module === props.moduleKey),
)
const sourceColumns = computed(() => {
  const first = sources.value?.items[0]
  if (!first) return []
  return Object.keys(first).filter((key) => !['id', 'status', 'claimable', 'linked_filters'].includes(key))
})
const sourceStatusById = computed(() => {
  const map = new Map<string, string>()
  for (const item of sources.value?.items ?? []) map.set(String(item.id), String(item.status))
  return map
})

function sourceHint(row: EntryRow): string {
  const linkField = sources.value?.link_field
  if (!sources.value || !linkField) return ''
  const refId = row[linkField]
  if (refId === undefined || refId === null || refId === '') return ''
  const status = sourceStatusById.value.get(String(refId))
  if (!status) return '来源缺失'
  return status === '已确认' ? '来源已确认' : '等料中'
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(props.moduleKey, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate(prefill: Record<string, string> = {}) {
  createValues.value = Object.fromEntries(meta.value.fields.map((field) => [field, prefill[field] ?? '']))
  activeIntent = null
  errorMessage.value = ''
  showCreate.value = true
}

function summarize(values: Record<string, string>): string {
  return meta.value.fields
    .slice(0, 2)
    .map((field) => `${field}=${values[field] || '—'}`)
    .join('，')
}

function applyReceipt(intent: PendingIntent, receipt: Receipt | undefined, note: string) {
  if (!receipt) {
    updateIntent(intent.intentId, { state: 'done', note })
    return
  }
  updateIntent(intent.intentId, {
    state: 'done',
    entryId: receipt.entry_id,
    owner: receipt.confirm_owner,
    note: `${note}（确认负责人：${receipt.confirm_owner ?? '—'}）`,
  })
}

async function submitCreate() {
  if (creating.value) return
  creating.value = true
  errorMessage.value = ''
  const key = props.moduleKey
  const values = { ...createValues.value }
  if (!activeIntent) {
    activeIntent = newIntent(key, values, currentOperator.value, summarize(values))
  }
  const intent = activeIntent
  try {
    const result = await createEntry(key, values, {
      intentId: intent.intentId,
      handoverToken: intent.token,
      operator: currentOperator.value,
    })
    if (!result.ok) {
      // 业务拒绝（必填缺失、校验失败）：回执已明确，按提示改完再提交同一意图
      updateIntent(intent.intentId, { note: `登记被拒：${result.message}` })
      if (props.moduleKey === key) errorMessage.value = result.message
      return
    }
    applyReceipt(intent, result.receipt, '登记已生效')
    if (props.moduleKey === key) {
      showCreate.value = false
      await Promise.all([reload(), loadSources()])
    }
  } catch (error) {
    // 超时或断网：意图保留，可重试、可交接，回切后也能核对是否已生效
    const message = error instanceof Error ? error.message : '登记失败'
    updateIntent(intent.intentId, { note: `未拿到回执：${message}，可重试或交接` })
    if (props.moduleKey === key) {
      errorMessage.value = `${message}（登记意图已保留，可重试或交接）`
    }
  } finally {
    creating.value = false
  }
}

async function retryIntent(intent: PendingIntent) {
  updateIntent(intent.intentId, { note: '重试中…' })
  try {
    const result = await createEntry(intent.module, intent.values, {
      intentId: intent.intentId,
      handoverToken: intent.token,
      operator: intent.operator,
    })
    if (!result.ok) throw new Error(result.message)
    applyReceipt(intent, result.receipt, '重试已受理，登记生效')
  } catch (error) {
    const message = error instanceof Error ? error.message : '重试失败'
    updateIntent(intent.intentId, { note: `重试仍未拿到回执：${message}` })
  }
  if (props.moduleKey === intent.module) await Promise.all([reload(), loadSources()])
}

async function checkReceipt(intent: PendingIntent) {
  try {
    const receipt = await fetchReceipt(intent.module, intent.intentId, currentOperator.value)
    if (!receipt) {
      updateIntent(intent.intentId, { note: '后端暂无回执，原请求可能未送达，可重试或交接' })
      return
    }
    applyReceipt(intent, receipt, `回执：${receipt.status}`)
  } catch (error) {
    const message = error instanceof Error ? error.message : '回执查询失败'
    updateIntent(intent.intentId, { note: message })
  }
}

function toggleClaim(intent: PendingIntent) {
  if (claimingId.value === intent.intentId) {
    claimingId.value = null
    return
  }
  claimingId.value = intent.intentId
  claimOperator.value = currentOperator.value
  claimToken.value = ''
}

async function claimIntent(intent: PendingIntent) {
  const operator = claimOperator.value.trim()
  const token = claimToken.value.trim()
  if (!operator || !token) {
    updateIntent(intent.intentId, { note: '接班需填写接班人值班员和交接凭据' })
    return
  }
  try {
    const result = await createEntry(intent.module, intent.values, {
      intentId: intent.intentId,
      handoverToken: token,
      operator,
      claim: true,
    })
    if (!result.ok) throw new Error(result.message)
    applyReceipt(intent, result.receipt, `已由 ${operator} 接班`)
    claimingId.value = null
  } catch (error) {
    const message = error instanceof Error ? error.message : '接班失败'
    updateIntent(intent.intentId, { note: message })
  }
  if (props.moduleKey === intent.module) await Promise.all([reload(), loadSources()])
}

function dropIntent(intent: PendingIntent) {
  removeIntent(intent.intentId)
}

function pickSource(item: SourceItem) {
  const linkField = sources.value?.link_field
  openCreate(linkField ? { [linkField]: String(item.id) } : {})
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  const key = props.moduleKey
  try {
    const result = await applyAction(key, Number(row.id), action, currentOperator.value)
    if (!result.ok) throw new Error(result.message)
    if (props.moduleKey === key) await Promise.all([reload(), loadSources()])
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function reload() {
  const key = props.moduleKey
  const seq = ++listSeq
  errorMessage.value = ''
  try {
    const payload = await listEntries(key, filters.value)
    if (seq !== listSeq || key !== props.moduleKey) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (seq !== listSeq || key !== props.moduleKey) return
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

async function loadSources() {
  const key = props.moduleKey
  try {
    const result = await listSources(key)
    if (key !== props.moduleKey) return
    sources.value = result
  } catch {
    if (key === props.moduleKey) sources.value = null
  }
}

onMounted(async () => {
  await Promise.all([reload(), loadSources()])
  // 回切到本模块时核对未完结的登记意图：原登记是否生效、确认负责人是谁
  const pending = pendingIntents.filter(
    (item) => item.module === props.moduleKey && item.state === 'pending',
  )
  for (const intent of pending) {
    await checkReceipt(intent)
  }
})
</script>
