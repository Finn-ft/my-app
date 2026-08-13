---
name: mock-sync
description: >
  Mock 数据与 API 类型定义自动同步。当 API 类型变更后，自动更新对应的 Mock 数据。
  Triggers: "同步mock" "mock数据" "mock类型" "更新mock" "mock不对" "mock过时",
  admin/src/api/*.ts 文件变更后自动触发 mock 一致性检查。
---

# Mock 数据同步工作流

确保 `admin/src/mock/<module>.ts` 与 `admin/src/api/<module>.ts` 的类型定义保持一致。

## 核心原则

```
API 类型 = Mock 的唯一数据源
Mock 的类型必须与 API 返回类型完全一致
不一致的 Mock 会导致开发时看到的页面效果 ≠ 真实接口效果
```

## 流程（3 步）

### 步骤 1：提取 API 类型定义

读取 `admin/src/api/<module>.ts`，提取每个 API 函数：

1. **函数签名**：参数类型和返回值类型
2. **返回值泛型参数**：`request.get<UserListResult>(...)` → 追踪 `UserListResult` 定义
3. **类型文件**：如果类型定义在独立的 `.d.ts` 或 `types/` 文件中，追溯读取

输出：每个 API 函数的完整返回类型结构

### 步骤 2：Mock 数据对比

读取 `admin/src/mock/<module>.ts`，对比：

| 检查项 | 如果 Mock 用了类型标注 | 如果 Mock 没标类型 |
|--------|----------------------|-------------------|
| 返回结构是否与 API 类型一致 | TypeScript 编译报错能发现 | 手动对比字段 |
| 字段名是否匹配 | `const mock: XxxResult = {...}` 自然检查 | 逐个比对 |
| 字段类型是否匹配 | ✅ | ❌ 容易遗漏 |
| 分页结构是否一致 | `PageResult<T>` 是否正确 | 对比字段结构 |

### 步骤 3：自动修复

**自动同步内容：**

1. **Mock 缺少字段** → 根据 API 类型定义，自动生成 mock 值
   - `string` → 生成中文占位文本
   - `number` → 生成合理的数值
   - `boolean` → 默认 `false`
   - `enum` → 取枚举第一个值
   - `Date` → 当前时间戳或 ISO 字符串
   - `Array<T>` → 生成 1-3 条符合 T 结构的数据
   - `T | null` → 交替生成 null 和非 null

2. **Mock 多了字段** → 自动删除（API 不返回的字段不应该出现在 mock 中）

3. **Mock 字段类型不匹配** → 自动修正为 API 类型定义

4. **Mock 没有类型标注** → 自动添加：
   ```ts
   import type { XxxResult } from '../api/xxx'
   const mockData: XxxResult = { ... }
   ```

**不自动处理的情况（需要用户确认）：**
- API 返回类型本身看起来不合理（如所有字段可选）
- Mock 中有业务意义的测试数据需要保留但类型变更了

## 输出格式

```
[Mock 同步报告]
- 模块：admin/src/mock/finance.ts
- 关联 API：admin/src/api/finance.ts
- 变更：
  ✅ 添加了 getFinanceList 的 Mock（之前缺失）
  ✅ 修正 FinanceRecord.createdAt 类型：string → number
  ✅ 新增字段 FinanceRecord.status
  ✅ 删除字段 FinanceRecord.oldField（API 中已移除）
  🟡 添加了类型标注 import type
```

## 规则

1. **Mock 变量必须在模块顶层声明**（项目规范）
2. **Mock 数据量**：列表类至少 5 条（覆盖分页场景），详情类 1-2 条（覆盖正常+边界）
3. **Mock 数据多样性**：字符串长度不一、数值有差异、枚举值多样化
4. **禁止生成真实数据**：不生成真实手机号、真实身份证号、真实地址
