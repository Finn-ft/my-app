---
name: error-boundary
description: >
  检查代码中所有 async 函数、Promise、API 调用的异常处理是否完整。
  Triggers: "检查异常" "异常处理" "try catch" "错误处理" "白屏" "崩溃",
  写完新功能后自动扫描缺少 try-catch 的异步操作和缺少 errorBoundary 的组件。
---

# 异常处理检查工作流

扫描前端代码中的异步操作，发现缺少异常处理的点，防止白屏和静默崩溃。

## 核心原则

```
没有 try-catch 的 async = 潜在白屏
没有 .catch() 的 Promise = 静默崩溃
没有 error 状态的组件 = 用户看不到任何反馈
```

## 流程（3 步）

### 步骤 1：异步操作盘点

扫描目标文件，找出所有：

**(a) async 函数**
```ts
// 找到这样的函数 → 检查内部是否有 try-catch
async function fetchData() { ... }
const fetchData = async () => { ... }
```

**(b) Promise 调用**
```ts
// 找到这样的调用 → 检查是否有 .catch() 或 await + try-catch
api.getUsers(params)
request.post(url, data)
fetch(url)
```

**(c) 组件内的异步操作**
```vue
<script setup>
// 找 onMounted 中的 async、按钮点击中的 async 等
onMounted(async () => { ... })              // ← 必须 try-catch
const handleSubmit = async () => { ... }    // ← 必须 try-catch
</script>
```

**(d) Vue 的异步 setup**
```vue
<script setup>
// 顶层 await 必须配合 <Suspense> + errorBoundary
const data = await api.getData()  // ← 如果没有 Suspense，危险
</script>
```

### 步骤 2：分级评定

对每个未处理的异步操作，按影响范围分级：

| 级别 | 场景 | 影响 |
|------|------|------|
| **CRITICAL** | 页面初始化（onMounted/顶层 await）无 try-catch | 整个页面白屏 |
| **HIGH** | 用户操作（提交/删除/保存）无 try-catch | 操作无声失败，用户不知道 |
| **MEDIUM** | 列表刷新/搜索无 try-catch | 搜索功能静默失效 |
| **LOW** | 非关键数据获取无 try-catch（如通知数量） | 小功能失效，不影响主要功能 |

### 步骤 3：自动修复

**自动添加异常处理模板：**

```ts
// 修复前：页面级 async
onMounted(async () => {
  const res = await api.getData()
  data.value = res.data
})

// 修复后：带错误状态
const error = ref<string | null>(null)
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  error.value = null
  try {
    const res = await api.getData()
    data.value = res.data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '数据加载失败'
    console.error('[ComponentName] 加载数据失败:', e)
  } finally {
    loading.value = false
  }
})
```

```ts
// 修复前：按钮操作
const handleDelete = async (id: number) => {
  await api.deleteItem(id)
  ElMessage.success('删除成功')
}

// 修复后
const handleDelete = async (id: number) => {
  try {
    await api.deleteItem(id)
    ElMessage.success('删除成功')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败，请重试')
    console.error('[ComponentName] 删除失败:', e)
  }
}
```

## 输出格式

```
[异常处理检查报告]
- 扫描文件：X 个
- 异步操作总共：Y 个
- ✅ 已正确处理：A 个
- ✅ 本次自动修复：B 个
- 🟡 需手动处理：C 个（复杂业务逻辑）
- ❌ CRITICAL：D 个（页面级无 try-catch）

修复详情：
- admin/src/views/Finance/index.vue:42 → onMounted 添加 try-catch + error 状态
- admin/src/views/Finance/components/Form.vue:78 → handleSubmit 添加 try-catch
```

## 规则

1. **禁止 `catch {}` 空处理** — 异常必须被记录或展示
2. **禁止 `catch (e) { throw e }`** — 重新抛出不等于处理
3. **console.error 带组件名** — 方便定位问题来源
4. **用户可见的错误用 ElMessage** — 开发者可见的错误用 console.error
