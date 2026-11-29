/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  receipt?: Receipt
}

/** 办理回执：登记意图的处理结果，任何值班员都能查；
 * 交接凭据只在确认负责人查询时下发。 */
export type Receipt = {
  module: string
  entity: string
  intent_id: string
  entry_id: number
  operator: string | null
  confirm_owner: string | null
  status: string
  result: 'created' | 'replayed' | 'handover' | 'rejected' | 'receipt'
  handover_token?: string
}

/** 可领来源：下游工段可领取的上游单据（如过滤工段领取采收批次） */
export type SourceItem = {
  id: number
  status: string
  claimable: boolean
  linked_filters: number[]
  [field: string]: string | number | boolean | number[]
}

export type SourcesResult = {
  entity: string
  link_field: string
  items: SourceItem[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
