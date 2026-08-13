import request from '@/utils/http'

/** 运单状态标签映射 */
export const STATUS_LABELS: Record<string, string> = {
  pending: '待发运',
  transit: '在途',
  arrived: '到库',
  unloading: '待接卸',
  completed: '已完成',
  cancelled: '已取消',
  draft: '草稿'
}

/** 运单状态日志 */
export interface WaybillStatusLog {
  id: number
  remark: string
  operatedAt: string
  operatedBy: string
}

/** 运单 */
export interface Waybill {
  id: number
  waybillNo: string
  status: string
  plateNo: string
  refineryName: string
  depotName: string
  oilType: string
  planWeight: number
  carrierName: string
  driverName: string
  createdBy: string
  planDepartTime?: string
  departTime?: string
  loadConfirmWeight?: number
  outboundWeight?: number
  inboundWeight?: number
  actualWeight?: number
  createdAt: string
}

/**
 * 获取运单详情（含状态日志）
 * @param id 运单ID
 */
export function getWaybillDetail(id: number) {
  return request.get<Waybill & { statusLogs: WaybillStatusLog[] }>({
    url: `/admin/waybill/detail/${id}`
  })
}
