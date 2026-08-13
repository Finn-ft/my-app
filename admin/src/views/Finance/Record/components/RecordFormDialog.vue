<!--
  收支记录表单弹窗
  支持新增和编辑两种模式，编辑模式下自动获取详情回填
  通过 v-model:visible 控制显隐，@success 通知父组件刷新
-->
<template>
  <ElDialog
    :model-value="visible"
    :title="isEdit ? '编辑记录' : '记一笔'"
    width="480px"
    :close-on-click-modal="false"
    @update:model-value="$emit('update:visible', $event)"
    @closed="handleClosed"
  >
    <ElForm ref="formRef" :model="formData" :rules="formRules" label-width="80px">
      <ElFormItem label="金额" prop="amount">
        <ElInputNumber
          v-model="formData.amount"
          :min="0.01"
          :precision="2"
          :controls="false"
          placeholder="请输入金额"
          style="width: 100%"
        />
      </ElFormItem>
      <ElFormItem label="类型" prop="type">
        <ElSelect
          v-model="formData.type"
          placeholder="请选择类型"
          style="width: 100%"
          @change="handleTypeChange"
        >
          <ElOption label="收入" :value="1" />
          <ElOption label="支出" :value="2" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="分类" prop="category">
        <ElSelect v-model="formData.category" placeholder="请选择分类" style="width: 100%">
          <ElOption v-for="cat in currentCategories" :key="cat" :label="cat" :value="cat" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="日期" prop="transDate">
        <ElDatePicker
          v-model="formData.transDate"
          type="date"
          placeholder="选择日期"
          value-format="YYYY-MM-DD"
          style="width: 100%"
        />
      </ElFormItem>
      <ElFormItem label="备注" prop="remark">
        <ElInput
          v-model="formData.remark"
          type="textarea"
          :rows="3"
          maxlength="200"
          show-word-limit
          placeholder="最多200字"
        />
      </ElFormItem>
    </ElForm>
    <template #footer>
      <ElButton @click="$emit('update:visible', false)">取消</ElButton>
      <ElButton type="primary" :loading="submitting" @click="handleSubmit">确定</ElButton>
    </template>
  </ElDialog>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import {
  getRecordDetail,
  addRecord,
  updateRecord,
  type RecordItem,
  type AddRecordParams
} from '@/api/finance'
import { INCOME_CATEGORIES, EXPENSE_CATEGORIES } from '../../constants'

// ==================== 分类常量 ====================
// 从 ../constants.ts 导入，见上方 import

// ==================== Props & Emits ====================
const props = defineProps<{
  visible: boolean
  editId: number | null
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  'success': []
}>()

// ==================== 表单状态 ====================
const isEdit = computed(() => props.editId !== null)
const submitting = ref(false)
const formRef = ref<FormInstance>()

interface FormModel {
  amount: number | null
  type: number | null
  category: string
  transDate: string
  remark: string
}

const formData = reactive<FormModel>({
  amount: null,
  type: null,
  category: '',
  transDate: '',
  remark: ''
})

const formRules: FormRules = {
  amount: [
    { required: true, message: '请填写金额', trigger: 'blur' },
    { type: 'number', min: 0.01, message: '金额必须大于 0', trigger: 'blur' }
  ],
  type: [{ required: true, message: '请选择类型', trigger: 'change' }],
  category: [{ required: true, message: '请选择分类', trigger: 'change' }],
  transDate: [{ required: true, message: '请选择日期', trigger: 'change' }]
}

// ==================== 分类联动 ====================
const currentCategories = computed(() => {
  if (formData.type === 1) return INCOME_CATEGORIES
  if (formData.type === 2) return EXPENSE_CATEGORIES
  return []
})

function handleTypeChange() {
  formData.category = ''
}

// ==================== 表单重置 ====================
function resetForm() {
  formData.amount = null
  formData.type = null
  formData.category = ''
  formData.transDate = new Date().toISOString().substring(0, 10)
  formData.remark = ''
  formRef.value?.resetFields()
}

// ==================== 弹窗打开时初始化 ====================
let fetchSeq = 0

watch(() => props.visible, async (now) => {
  if (!now) return
  resetForm()
  if (props.editId !== null) {
    const seq = ++fetchSeq
    try {
      const res = await getRecordDetail(props.editId)
      if (seq !== fetchSeq) return // 过期请求，忽略
      const d = res.data
      if (d) {
        formData.amount = d.amount
        formData.type = d.type
        formData.category = d.category
        formData.transDate = d.transDate
        formData.remark = d.remark || ''
      }
    } catch {
      if (seq !== fetchSeq) return // 过期请求，忽略
      ElMessage.error('获取记录详情失败')
      emit('update:visible', false)
    }
  }
})

function handleClosed() {
  resetForm()
}

// ==================== 提交 ====================
async function handleSubmit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const data: AddRecordParams = {
      amount: formData.amount!,
      type: formData.type!,
      category: formData.category,
      transDate: formData.transDate,
      remark: formData.remark || undefined
    }
    if (isEdit.value) {
      await updateRecord({ id: props.editId!, ...data })
      ElMessage.success('编辑成功')
    } else {
      await addRecord(data)
      ElMessage.success('新增成功')
    }
    emit('update:visible', false)
    emit('success')
  } catch {
    ElMessage.error('操作失败，请重试')
  } finally {
    submitting.value = false
  }
}
</script>
