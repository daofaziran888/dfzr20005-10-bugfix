/** 登记意图台账：提交未拿到回执的登记先记在这里。
 *
 * 切页、刷新都不丢；回到原模块时按意图编号去后端核对回执，
 * 知道原登记是否生效、确认负责人是谁。重试复用同一个意图编号，
 * 后端凭它幂等，不会多生成一笔。
 */
import { reactive, watch } from 'vue'

export type PendingIntent = {
  module: string
  intentId: string
  /** 交接凭据：交给接班人即可接办这笔登记 */
  token: string
  /** 登记人（原值班员） */
  operator: string
  values: Record<string, string>
  summary: string
  state: 'pending' | 'done'
  note: string
  entryId: number | null
  owner: string | null
  createdAt: number
}

const STORAGE_KEY = 'bee.pendingIntents.v1'

function load(): PendingIntent[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export const pendingIntents = reactive<PendingIntent[]>(load())

watch(
  pendingIntents,
  (value) => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
    } catch {
      /* 写不进去时内存里仍可用 */
    }
  },
  { deep: true },
)

function newId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `intent-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

export function newIntent(
  module: string,
  values: Record<string, string>,
  operator: string,
  summary: string,
): PendingIntent {
  const intent: PendingIntent = {
    module,
    intentId: newId(),
    token: newId(),
    operator,
    values: { ...values },
    summary,
    state: 'pending',
    note: '',
    entryId: null,
    owner: null,
    createdAt: Date.now(),
  }
  pendingIntents.push(intent)
  return intent
}

export function updateIntent(intentId: string, patch: Partial<PendingIntent>): void {
  const intent = pendingIntents.find((item) => item.intentId === intentId)
  if (intent) Object.assign(intent, patch)
}

export function removeIntent(intentId: string): void {
  const index = pendingIntents.findIndex((item) => item.intentId === intentId)
  if (index >= 0) pendingIntents.splice(index, 1)
}
