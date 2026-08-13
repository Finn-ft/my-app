---
name: component-doc
description: >
  页面编写完成后自动生成组件树文档，记录组件结构、数据流和 Props 关系。
  Triggers: "组件文档" "component doc" "组件树" "生成文档" "页面结构",
  写完新页面或重构现有页面后自动触发。
---

# 组件文档生成工作流

为新完成或重构的页面生成组件树文档，降低后续维护者的理解成本。

## 核心原则

```
没有文档的页面 = 隐性技术债务
接手的人不看源码就不知道结构 = BUG
```

## 流程（3 步）

### 步骤 1：组件树提取

读取页面入口文件（如 `index.vue`），递归解析：

1. **直接 import 的子组件**：从 `<script setup>` 的 import 提取
2. **条件渲染组件**：`v-if` / `v-show` 包裹的组件 → 标注触发条件
3. **动态组件**：`<component :is="xxx">` → 标注可能的组件列表
4. **插槽组件**：`<slot>` / `<template #xxx>` → 标注插槽名称和位置
5. **全局注册组件**：Element Plus 等 UI 库的组件 → 标注使用位置

输出 ASCII 组件树：
```
FinancePage/
├── FinanceFilter          ← 筛选条件区
│   ├── el-select (状态)   ← v-model: status
│   ├── el-date-picker     ← v-model: dateRange
│   └── el-button (查询)   ← @click → emit('search')
├── FinanceTable           ← 数据表格
│   ├── el-table
│   │   ├── el-table-column (订单号)
│   │   ├── el-table-column (金额)
│   │   └── el-table-column (操作按钮)
│   └── el-pagination      ← v-model: currentPage, pageSize
└── FinanceDialog          ← 新增/编辑弹窗
    ├── el-dialog
    └── FinanceForm        ← 表单组件
        ├── el-input (金额)
        ├── el-select (类型)
        └── el-input (备注)
```

### 步骤 2：数据流分析

对每个组件标注：

| 项目 | 标注内容 | 示例 |
|------|---------|------|
| **Props** | 父传子数据 | `:data="list"` / `:visible="dialogVisible"` |
| **Emits** | 子传父事件 | `@update:visible` / `@submit="handleSubmit"` |
| **v-model** | 双向绑定 | `v-model:currentPage="page"` |
| **Provide/Inject** | 跨层级数据 | `provide('financeId', id)` |
| **Pinia Store** | 全局状态 | `useFinanceStore().records` |
| **API 调用** | 接口数据来源 | `onMounted → api.getFinanceList()` |

### 步骤 3：生成文档

生成 `docs/components/<module>/<page-name>.md`：

```markdown
---
module: FinanceManagement
page: FinanceList
created: 2026-07-27
updated: 2026-07-27
---

# FinanceList 页面组件文档

## 组件树
<ASCII 树结构>

## 组件详解

### FinanceFilter
- **职责**：提供筛选条件搜索
- **Props**：`modelValue: FilterParams`
- **Emits**：`update:modelValue` `search`
- **边界**：搜索条件为空时自动查询全部数据

### FinanceTable
- **职责**：展示财务记录列表，支持排序和行操作
- **Props**：`data: FinanceRecord[]` `loading: boolean`
- **Emits**：`edit(id)` `delete(id)` `page-change(params)`
- **依赖 API**：无（纯展示组件）

### FinanceDialog
- **职责**：新增/编辑弹窗容器
- **Props**：`visible: boolean` `mode: 'create' | 'edit'` `recordId?: number`
- **Emits**：`update:visible` `submitted`
- **子组件**：FinanceForm
- **API 调用**：`api.getFinanceDetail(id)`（编辑模式）

## 数据流一览

\`\`\`
用户操作 → FinanceFilter(search) → index.vue(handleSearch)
  → api.getFinanceList(params)
  → FinanceTable(:data) 重新渲染

用户点击编辑 → FinanceTable(emit:edit) → index.vue(handleEdit)
  → api.getFinanceDetail(id)
  → FinanceDialog(:record) → FinanceForm(:data) 渲染表单
\`\`\`

## 关键边界

- 删除操作需要二次确认（ElMessageBox.confirm）
- 空列表显示 <EmptyState> 组件
- 加载中显示 el-skeleton
- 网络错误显示 ElMessage.error + 重试按钮
```

## 输出格式

```
[组件文档已生成]
- 文件：docs/components/finance/FinanceList.md
- 组件数：5 个业务组件 + 12 个 UI 组件
- Props 关系：8 条
- Emits 关系：6 条
- API 调用：3 个（getFinanceList / getFinanceDetail / deleteFinance）
```

## 规则

1. **只生成业务组件文档** — Element Plus 等 UI 库组件不单独开章节
2. **Props/Emits 必须与源码一致** — 不能猜，必须从组件源码读
3. **边界情况要覆盖** — loading / empty / error / 权限不足
4. **文档放在 `docs/components/`** — 按模块分子目录
