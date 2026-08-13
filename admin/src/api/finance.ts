import request from '@/utils/http'

/** 分页列表返回 */
export interface RecordListResult {
  list: RecordItem[]
  pagination: { page: number; pageSize: number; total: number }
}

/** 收支记录条目 */
export interface RecordItem {
  id: number
  amount: number
  type: number
  category: string
  transDate: string
  remark: string | null
  createTime: string
  updateTime: string
}

/** 月度汇总 */
export interface SummaryResult {
  year: number
  month: number
  income: number
  expense: number
  balance: number
}

/** 列表查询参数 */
export interface RecordListParams {
  page?: number
  pageSize?: number
  keyword?: string
  type?: number
  category?: string
  startDate?: string
  endDate?: string
}

/** 新增参数 */
export interface AddRecordParams {
  amount: number
  type: number
  category: string
  transDate: string
  remark?: string
}

/** 更新参数 */
export interface UpdateRecordParams extends AddRecordParams {
  id: number
}

/**
 * 获取收支记录分页列表（含筛选）
 * @param params 分页+筛选参数
 */
export function getRecordList(params: RecordListParams) {
  return request.get<RecordListResult>({ url: '/admin/finance/record/list', params })
}

/**
 * 获取收支记录详情
 * @param id 记录ID
 */
export function getRecordDetail(id: number) {
  return request.get<RecordItem>({ url: `/admin/finance/record/detail/${id}` })
}

/**
 * 新增收支记录
 * @param data 记录数据
 */
export function addRecord(data: AddRecordParams) {
  return request.post<{ id: number }>({ url: '/admin/finance/record/add', data })
}

/**
 * 更新收支记录
 * @param data 含id的记录数据
 */
export function updateRecord(data: UpdateRecordParams) {
  return request.put<{ id: number }>({ url: '/admin/finance/record/update', data })
}

/**
 * 删除收支记录
 * @param id 记录ID
 */
export function deleteRecord(id: number) {
  return request.del<null>({ url: `/admin/finance/record/delete/${id}` })
}

/**
 * 批量删除收支记录
 * @param ids 记录ID数组
 */
export function batchDeleteRecords(ids: number[]) {
  return request.post<null>({ url: '/admin/finance/record/batch-delete', data: { ids } })
}

/**
 * 获取月度收支汇总
 * @param year 年份
 * @param month 月份（1-12）
 */
export function getSummary(year: number, month: number) {
  return request.get<SummaryResult>({
    url: '/admin/finance/record/summary',
    params: { year, month }
  })
}
