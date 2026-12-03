/** 整改看板、偏差整改清单与回执的类型定义。 */

export type RectificationItem = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  偏差单号?: string
  有效偏差单号?: string
  偏差编号?: string
  偏差描述?: string
  偏差状态?: string
  整改区域?: string
  整改要求?: string
  整改期限?: string
  负责人?: string
  附注?: string
  原偏差单号?: string | null
  合并状态?: string | null
  所属偏差?: string
  领取人?: string | null
  回执编号?: string | null
  巡检人?: string | null
  整改意见?: string | null
  签收状态?: string | null
  回执状态?: string | null
  可执行动作?: string[]
  [field: string]: string | number | boolean | null | string[] | undefined
}

export type BoardGroup = {
  偏差编号: string
  偏差描述?: string
  整改项: RectificationItem[]
  待办: number
}

export type BoardResult = {
  items: RectificationItem[]
  groups: BoardGroup[]
  total: number
  待办总数: number
}

export type RegionState = {
  区域: string
  整改项id?: number | null
  回执编号?: string | null
  巡检人?: string | null
  整改意见?: string | null
  签收状态: string
  办妥: boolean
  已签收: boolean
}

export type ReceiptRow = {
  id: number
  回执编号?: string
  偏差单号?: string
  有效偏差单号?: string
  原偏差单号?: string | null
  区域?: string
  整改意见?: string
  巡检人?: string
  签收状态?: string
  状态?: string
  计入?: boolean
  计入说明?: string
  [field: string]: string | number | boolean | null | undefined
}

export type MergeLog = {
  id: number
  原单号: string
  目标单号: string
  原登记来源?: string
  原偏差描述?: string
  合并人?: string
}

export type ChecklistResult = {
  有效偏差单号: string
  偏差: Record<string, unknown> | null
  整改区域: string[]
  整改项: RectificationItem[]
  回执: ReceiptRow[]
  分区: RegionState[]
  已收齐区域: string[]
  已签收区域: string[]
  待办区域: string[]
  本轮收齐: boolean
  本轮签收齐: boolean
  合并记录: MergeLog[]
}

export type DeviationBoardRow = {
  id: number
  偏差编号: string
  偏差描述?: string
  状态?: string
  整改区域: string[]
  分区: RegionState[]
  整改项: RectificationItem[]
  回执: ReceiptRow[]
  合并记录: MergeLog[]
  本轮收齐: boolean
  本轮签收齐: boolean
  待办区域: string[]
}

export type DeviationBoardResult = {
  items: DeviationBoardRow[]
  total: number
}

export type LookupResult = {
  单号: string
  偏差编号?: string
  有效单号?: string
  已合并: boolean
  合并到?: string
  登记来源: string
  偏差?: Record<string, unknown>
  有效偏差?: Record<string, unknown> | null
  合并记录: MergeLog[]
  已有回执: ReceiptRow[]
  回执: ReceiptRow[]
  整改项: RectificationItem[]
  分区: RegionState[]
  本轮收齐: boolean
}
