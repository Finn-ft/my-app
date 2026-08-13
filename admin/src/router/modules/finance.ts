/**
 * 财务管理路由模块
 * 对应菜单：财务管理 > 收支记录
 */
import { AppRouteRecord } from '@/types/router'

export const financeRoutes: AppRouteRecord = {
  path: '/finance',
  name: 'Finance',
  component: () => import('@/views/index/index.vue'),
  meta: {
    title: 'menus.finance.title',
    icon: 'Money',
    isFirstLevel: true
  },
  children: [
    {
      path: 'record',
      name: 'FinanceRecord',
      component: () => import('@/views/Finance/Record/index.vue'),
      meta: {
        title: 'menus.finance.record',
        keepAlive: true
      }
    },
    {
      path: 'analysis',
      name: 'FinanceAnalysis',
      component: () => import('@/views/Finance/Record/index.vue'),
      meta: {
        title: 'menus.finance.analysis',
        link: 'http://localhost:5000'
      }
    }
  ]
}
