// @ts-nocheck
/**
 * 收支记录 Mock 数据
 * 模块级持久化数组，模拟后端 CRUD + 聚合统计
 */

// 初始 Mock 数据
export const mockRecords = [
  {
    id: 1,
    amount: 15000,
    type: 1,
    category: '工资',
    transDate: '2026-07-15',
    remark: '七月工资',
    createTime: '2026-07-15 10:00:00',
    updateTime: '2026-07-15 10:00:00'
  },
  {
    id: 2,
    amount: 35.5,
    type: 2,
    category: '餐饮',
    transDate: '2026-07-15',
    remark: '午餐',
    createTime: '2026-07-15 12:30:00',
    updateTime: '2026-07-15 12:30:00'
  },
  {
    id: 3,
    amount: 200,
    type: 2,
    category: '购物',
    transDate: '2026-07-14',
    remark: '超市采购',
    createTime: '2026-07-14 18:00:00',
    updateTime: '2026-07-14 18:00:00'
  },
  {
    id: 4,
    amount: 5000,
    type: 1,
    category: '兼职',
    transDate: '2026-07-13',
    remark: null,
    createTime: '2026-07-13 09:00:00',
    updateTime: '2026-07-13 09:00:00'
  },
  {
    id: 5,
    amount: 85,
    type: 2,
    category: '交通',
    transDate: '2026-07-12',
    remark: '打车',
    createTime: '2026-07-12 08:30:00',
    updateTime: '2026-07-12 08:30:00'
  },
  {
    id: 6,
    amount: 3200,
    type: 2,
    category: '住房',
    transDate: '2026-07-01',
    remark: '七月房租',
    createTime: '2026-07-01 00:00:00',
    updateTime: '2026-07-01 00:00:00'
  },
  {
    id: 7,
    amount: 2000,
    type: 1,
    category: '投资',
    transDate: '2026-06-28',
    remark: '基金收益',
    createTime: '2026-06-28 15:00:00',
    updateTime: '2026-06-28 15:00:00'
  },
  {
    id: 8,
    amount: 199.9,
    type: 2,
    category: '娱乐',
    transDate: '2026-06-25',
    remark: '电影票',
    createTime: '2026-06-25 19:30:00',
    updateTime: '2026-06-25 19:30:00'
  }
]

let nextId = mockRecords.length + 1

/** 记录列表（含筛选 + 分页） */
export function getRecordListMock(params: any = {}) {
  const { keyword, type, category, startDate, endDate, page = 1, pageSize = 20 } = params || {}
  let filtered = [...mockRecords]

  if (keyword) {
    const kw = String(keyword)
    filtered = filtered.filter(
      (r) => r.category.includes(kw) || (r.remark && r.remark.includes(kw))
    )
  }
  const typeNum = type !== undefined && type !== null && type !== '' ? Number(type) : undefined
  if (typeNum !== undefined && !isNaN(typeNum)) {
    filtered = filtered.filter((r) => r.type === typeNum)
  }
  if (category) {
    filtered = filtered.filter((r) => r.category === category)
  }
  if (startDate) {
    filtered = filtered.filter((r) => r.transDate >= startDate)
  }
  if (endDate) {
    filtered = filtered.filter((r) => r.transDate <= endDate)
  }

  // 按日期倒序
  filtered.sort((a, b) => new Date(b.transDate).getTime() - new Date(a.transDate).getTime())

  const total = filtered.length
  const p = Math.max(Number(page) || 1, 1)
  const ps = Math.min(Math.max(Number(pageSize) || 20, 1), 100)
  const start = (p - 1) * ps
  const list = filtered.slice(start, start + ps)

  return { list, pagination: { page: p, pageSize: ps, total } }
}

/** 记录详情 */
export function getRecordDetailMock(id: number) {
  return mockRecords.find((r) => r.id === id) || null
}

/** 新增记录 */
export function addRecordMock(data: any) {
  const record = {
    id: nextId++,
    amount: Number(data.amount),
    type: Number(data.type),
    category: String(data.category),
    transDate: String(data.transDate),
    remark: data.remark || null,
    createTime: new Date().toISOString().replace('T', ' ').substring(0, 19),
    updateTime: new Date().toISOString().replace('T', ' ').substring(0, 19)
  }
  mockRecords.unshift(record)
  return record
}

/** 更新记录 */
export function updateRecordMock(data: any) {
  const idx = mockRecords.findIndex((r) => r.id === data.id)
  if (idx === -1) return null
  const updated = {
    ...mockRecords[idx],
    ...data,
    updateTime: new Date().toISOString().replace('T', ' ').substring(0, 19)
  }
  mockRecords[idx] = updated
  return updated
}

/** 删除记录 */
export function deleteRecordMock(id: number) {
  const idx = mockRecords.findIndex((r) => r.id === id)
  if (idx === -1) return false
  mockRecords.splice(idx, 1)
  return true
}

/** 批量删除 */
export function batchDeleteRecordMock(ids: number[]) {
  for (const id of ids) {
    const idx = mockRecords.findIndex((r) => r.id === id)
    if (idx !== -1) mockRecords.splice(idx, 1)
  }
  return true
}

/** 月度汇总 */
export function getSummaryMock(year: number, month: number) {
  const prefix = `${year}-${String(month).padStart(2, '0')}`
  let income = 0
  let expense = 0
  for (const r of mockRecords) {
    if (r.transDate && r.transDate.startsWith(prefix)) {
      if (r.type === 1) income += Number(r.amount)
      else if (r.type === 2) expense += Number(r.amount)
    }
  }
  return { year, month, income, expense, balance: income - expense }
}
