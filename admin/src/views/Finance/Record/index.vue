<!--
  记账首页 — 收支记录
  聚合月度汇总统计、筛选查询、记录列表、新增/编辑/删除功能
  参考：SRS 3.5.1 收支记录，LLD API 清单 5.2
-->
<template>
  <div class="finance-record-page">
    <!-- 月度汇总统计卡片 -->
    <div class="summary-cards">
      <ElCard shadow="never" class="summary-card">
        <div class="card-label">本月收入</div>
        <div class="card-value income-value">¥ {{ summary.income.toFixed(2) }}</div>
      </ElCard>
      <ElCard shadow="never" class="summary-card">
        <div class="card-label">本月支出</div>
        <div class="card-value expense-value">¥ {{ summary.expense.toFixed(2) }}</div>
      </ElCard>
      <ElCard shadow="never" class="summary-card">
        <div class="card-label">本月结余</div>
        <div class="card-value" :class="summary.balance >= 0 ? 'income-value' : 'expense-value'">
          ¥ {{ summary.balance.toFixed(2) }}
        </div>
      </ElCard>
      <!-- 月份切换 -->
      <ElCard shadow="never" class="summary-card month-card">
        <div class="card-label">统计月份</div>
        <ElDatePicker
          v-model="summaryMonth"
          type="month"
          placeholder="选择月份"
          format="YYYY年M月"
          value-format="YYYY-MM"
          :clearable="false"
          style="width: 100%"
          @change="handleMonthChange"
        />
      </ElCard>
    </div>

    <!-- 筛选栏 -->
    <ElCard shadow="never" class="filter-card">
      <ElForm :inline="true" :model="filterForm" class="filter-form">
        <ElFormItem label="类型">
          <ElSelect
            v-model="filterForm.type"
            placeholder="全部"
            clearable
            style="width: 120px"
            @change="handleTypeFilterChange"
          >
            <ElOption label="全部" value="" />
            <ElOption label="收入" :value="1" />
            <ElOption label="支出" :value="2" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="分类">
          <ElSelect v-model="filterForm.category" placeholder="全部" clearable style="width: 160px">
            <ElOption v-for="cat in currentFilterCategories" :key="cat" :label="cat" :value="cat" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="日期范围">
          <ElDatePicker
            v-model="filterForm.dateRange"
            type="daterange"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 260px"
          />
        </ElFormItem>
        <ElFormItem>
          <ElButton type="primary" :icon="Search" @click="handleSearch">搜索</ElButton>
          <ElButton @click="handleReset">重置</ElButton>
        </ElFormItem>
      </ElForm>
    </ElCard>

    <!-- 记录列表 -->
    <ElCard shadow="never" class="table-card">
      <!-- 工具栏 -->
      <div class="table-toolbar">
        <ElButton type="primary" :icon="Plus" @click="handleOpenAdd">记一笔</ElButton>
      </div>

      <ElTable v-loading="loading" :data="tableData" stripe height="100%" class="record-table">
        <ElTableColumn prop="transDate" label="日期" width="120" />
        <ElTableColumn label="类型" width="90">
          <template #default="{ row }">
            <ElTag :type="row.type === 1 ? 'success' : 'warning'" size="small">
              {{ row.type === 1 ? '收入' : '支出' }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="category" label="分类" width="100" />
        <ElTableColumn label="金额" width="130" align="right">
          <template #default="{ row }">
            <span :class="row.type === 1 ? 'income-text' : 'expense-text'">
              {{ row.type === 1 ? '+' : '-' }}¥ {{ Number(row.amount).toFixed(2) }}
            </span>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="remark" label="备注" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">{{ row.remark || '-' }}</template>
        </ElTableColumn>
        <ElTableColumn label="操作" width="150" fixed="right" align="center">
          <template #default="{ row }">
            <ElButton link type="primary" @click="handleOpenEdit(row as RecordItem)">编辑</ElButton>
            <ElButton link type="danger" @click="handleDelete(row as RecordItem)">删除</ElButton>
          </template>
        </ElTableColumn>
      </ElTable>

      <!-- 分页 -->
      <div class="table-pagination">
        <ElPagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.pageSize"
          :total="pagination.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next, jumper"
          @current-change="handlePageChange"
          @size-change="handlePageSizeChange"
        />
      </div>
    </ElCard>

    <!-- 新增/编辑弹窗 -->
    <RecordFormDialog v-model:visible="dialogVisible" :edit-id="editingId" @success="handleFormSuccess" />
  </div>
</template>

<script setup lang="ts">
  import { ref, reactive, computed, onMounted } from 'vue'
  import { ElMessage, ElMessageBox } from 'element-plus'
  import { Search, Plus } from '@element-plus/icons-vue'
  import {
    getRecordList,
    deleteRecord,
    getSummary,
    type RecordItem,
    type RecordListParams,
    type SummaryResult
  } from '@/api/finance'
  import RecordFormDialog from './components/RecordFormDialog.vue'
  import { INCOME_CATEGORIES, EXPENSE_CATEGORIES } from '../constants'

  defineOptions({ name: 'FinanceRecord' })

  // ==================== 汇总统计 ====================
  const now = new Date()
  const summaryMonth = ref(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`)
  const summary = reactive<SummaryResult>({
    year: now.getFullYear(),
    month: now.getMonth() + 1,
    income: 0,
    expense: 0,
    balance: 0
  })

  async function fetchSummary() {
    try {
      const [y, m] = summaryMonth.value.split('-').map(Number)
      const res = await getSummary(y, m)
      Object.assign(summary, res.data || { year: y, month: m, income: 0, expense: 0, balance: 0 })
    } catch {
      // 汇总数据获取失败，保持当前值，不阻断用户操作
    }
  }

  function handleMonthChange() {
    fetchSummary()
    fetchList()
  }

  // ==================== 筛选 ====================
  const filterForm = reactive({
    type: undefined as number | undefined,
    category: '',
    dateRange: [] as string[]
  })

  // 筛选分类随类型联动
  const currentFilterCategories = computed(() => {
    if (filterForm.type === undefined || filterForm.type === null)
      return [...INCOME_CATEGORIES, ...EXPENSE_CATEGORIES]
    return filterForm.type === 1 ? INCOME_CATEGORIES : EXPENSE_CATEGORIES
  })

  function handleTypeFilterChange() {
    filterForm.category = ''
  }

  // ==================== 列表 ====================
  const loading = ref(false)
  const tableData = ref<RecordItem[]>([])
  const pagination = reactive({ page: 1, pageSize: 20, total: 0 })

  async function fetchList() {
    loading.value = true
    try {
      const params: RecordListParams = { page: pagination.page, pageSize: pagination.pageSize }
      if (filterForm.type !== undefined && filterForm.type !== null) params.type = filterForm.type
      if (filterForm.category) params.category = filterForm.category
      if (filterForm.dateRange && filterForm.dateRange.length === 2) {
        // 日期倒置校验
        if (filterForm.dateRange[0] > filterForm.dateRange[1]) {
          ElMessage.warning('开始日期不能晚于结束日期')
          loading.value = false
          return
        }
        params.startDate = filterForm.dateRange[0]
        params.endDate = filterForm.dateRange[1]
      }
      const res = await getRecordList(params)
      const data = res.data
      tableData.value = data?.list || []
      if (data?.pagination) Object.assign(pagination, data.pagination)
    } finally {
      loading.value = false
    }
  }

  function handleSearch() {
    pagination.page = 1
    fetchList()
  }
  function handleReset() {
    filterForm.type = undefined
    filterForm.category = ''
    filterForm.dateRange = []
    pagination.page = 1
    fetchList()
  }
  function handlePageChange() {
    fetchList()
  }
  function handlePageSizeChange() {
    pagination.page = 1
    fetchList()
  }

  // ==================== 新增/编辑弹窗 ====================
  const dialogVisible = ref(false)
  const editingId = ref<number | null>(null)

  /** 打开新增弹窗 */
  function handleOpenAdd() {
    editingId.value = null
    dialogVisible.value = true
  }

  /** 打开编辑弹窗，传入记录 ID，由子组件自行获取详情 */
  function handleOpenEdit(row: RecordItem) {
    editingId.value = row.id
    dialogVisible.value = true
  }

  /** 表单提交成功后的回调 */
  function handleFormSuccess() {
    fetchList()
    fetchSummary()
  }

  // ==================== 删除 ====================
  async function handleDelete(row: RecordItem) {
    try {
      await ElMessageBox.confirm('确定删除这笔记录？删除后不可恢复', '提示', {
        type: 'warning',
        confirmButtonText: '确定',
        cancelButtonText: '取消'
      })
    } catch {
      return // 用户取消删除
    }
    try {
      await deleteRecord(row.id)
      ElMessage.success('删除成功')
      fetchList()
      fetchSummary()
    } catch {
      ElMessage.error('操作失败，请重试')
    }
  }

  // ==================== 初始化 ====================
  onMounted(() => {
    fetchSummary()
    fetchList()
  })
</script>

<style scoped>
  .finance-record-page {
    height: 100%;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  /* 汇总统计卡片区 */
  .summary-cards {
    flex-shrink: 0;
    display: flex;
    gap: 16px;
  }
  .summary-card {
    flex: 1;
    min-width: 0;
    border: none !important;
    box-shadow: none !important;
    border-radius: 12px;
    padding: 4px 0;
  }
  .summary-card .card-label {
    font-size: 13px;
    color: var(--art-text-gray-600, #86909c);
    margin-bottom: 8px;
  }
  .summary-card .card-value {
    font-size: 26px;
    font-weight: 700;
    color: var(--art-text-gray-1000, #1d2129);
  }

  .income-value {
    color: #22c55e !important;
  }
  .expense-value {
    color: #ef4444 !important;
  }

  /* 筛选卡片 */
  .filter-card {
    flex-shrink: 0;
    border: none !important;
    box-shadow: none !important;
    border-radius: 12px;
  }
  .filter-card :deep(.el-card__body) {
    padding: 12px 20px;
  }
  .filter-form {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 0;
  }

  /* 表格卡片 */
  .table-card {
    flex: 1;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    border: none !important;
    box-shadow: none !important;
    border-radius: 12px;
  }
  .table-card :deep(.el-card__body) {
    flex: 1;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    padding: 16px 20px;
  }
  .table-toolbar {
    flex-shrink: 0;
    margin-bottom: 12px;
  }
  .record-table {
    flex: 1;
    overflow: hidden;
  }
  .table-pagination {
    flex-shrink: 0;
    display: flex;
    justify-content: flex-end;
    margin-top: 16px;
  }

  /* 金额颜色 */
  .income-text {
    color: #22c55e;
  }
  .expense-text {
    color: #ef4444;
  }
</style>
