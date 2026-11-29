import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  OverviewResult,
  PageResult,
  Receipt,
  SourcesResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export type CreateOptions = {
  /** 登记意图编号：同一意图重试幂等，后端不会多生成一笔 */
  intentId?: string
  /** 交接凭据：接班人凭它接办这笔登记 */
  handoverToken?: string
  /** 值班员：确认负责人判定依据 */
  operator?: string
  /** 是否接班办理 */
  claim?: boolean
  /** 超时毫秒数：登记默认给 8 秒，超时按"未拿到回执"处理 */
  timeoutMs?: number
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
  options: CreateOptions = {},
): Promise<ActionResult> {
  const response = await request(
    `/api/${key}`,
    {
      method: 'POST',
      body: JSON.stringify({
        values,
        intent_id: options.intentId ?? null,
        handover_token: options.handoverToken ?? null,
        operator: options.operator ?? null,
        claim: options.claim ?? false,
      }),
    },
    options.timeoutMs ?? 8000,
  )
  return await response.json()
}

export async function fetchReceipt(
  key: string,
  intentId: string,
  operator?: string,
): Promise<Receipt | null> {
  const query = operator ? `?operator=${encodeURIComponent(operator)}` : ''
  const response = await request(`/api/${key}/receipts/${encodeURIComponent(intentId)}${query}`)
  if (response.status === 404) return null
  if (!response.ok) throw new Error('回执查询失败')
  return await response.json()
}

export async function listSources(key: string): Promise<SourcesResult | null> {
  const response = await request(`/api/${key}/sources`)
  if (response.status === 404) return null
  if (!response.ok) throw new Error('可领来源读取失败')
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  operator?: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, operator: operator ?? null }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
