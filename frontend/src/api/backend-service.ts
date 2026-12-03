import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  BoardResult,
  ChecklistResult,
  DeviationBoardResult,
  LookupResult,
} from '@/data/rectification'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  values: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

/** 整改责任看板：按整改项展示待办，可由安全巡检视角或偏差视角读取。 */
export async function loadRectificationBoard(
  key: 'rectification' | 'safety' = 'rectification',
  filters: { region?: string; status?: string; keyword?: string; actionable?: boolean } = {},
): Promise<BoardResult> {
  const query = new URLSearchParams()
  if (filters.region) query.set('region', filters.region)
  if (filters.status) query.set('status', filters.status)
  if (filters.keyword) query.set('keyword', filters.keyword)
  if (filters.actionable) query.set('actionable', 'true')
  const response = await request(`/api/${key}/board?${query}`)
  if (!response.ok) throw new Error('整改看板读取失败')
  return await response.json()
}

/** 偏差页整改清单：两个区域各自对应的整改项与回执。 */
export async function loadDeviationChecklist(entryId: number): Promise<ChecklistResult> {
  const response = await request(`/api/deviation/${entryId}/checklist`)
  if (!response.ok) throw new Error('偏差整改清单读取失败')
  return await response.json()
}

/** 偏差页核对视图：每条偏差两区是否都已办妥。 */
export async function loadDeviationBoard(): Promise<DeviationBoardResult> {
  const response = await request('/api/deviation/rectification/board')
  if (!response.ok) throw new Error('偏差整改核对视图读取失败')
  return await response.json()
}

/** 凭原单号（含重复登记的旧号）查登记来源、合并去向与已有回执。 */
export async function lookupDeviation(number: string): Promise<LookupResult> {
  const query = new URLSearchParams({ number })
  const response = await request(`/api/deviation/lookup?${query}`)
  if (!response.ok) throw new Error(`偏差 ${number} 不存在或已归档`)
  return await response.json()
}

/** 合并重复偏差：提交有效单号与重复单号，回执仍可凭旧号找回。 */
export async function mergeDuplicateDeviation(
  number: string,
  duplicate: string,
  extra: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request('/api/deviation/merges', {
    method: 'POST',
    body: JSON.stringify({ values: { 偏差编号: number, 重复单号: duplicate, ...extra } }),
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
