---
name: api-integration-check
description: >
  前后端接口对接时自动验证字段名称、类型、必填/可选是否匹配。
  Triggers: "对接接口" "联调" "前后端对齐" "接口匹配" "字段不一致" "接口联调"
  写完 api/ 或 service/controller 后验证前后端数据契约一致性。
---

# API 接口联调检查工作流

检查前后端接口的数据契约是否一致，在联调前发现字段不匹配问题。

## 触发条件

1. 写完新的 API 函数（`admin/src/api/*.ts`）
2. 写完新的后端接口（`server/src/modules/*/`）
3. 用户明确要求检查联调

## 流程（4 步）

### 步骤 1：数据契约提取

**从前端 API 层提取：**
- 读取 `admin/src/api/<module>.ts`，提取每个函数的：
  - URL 路径和方法（GET/POST/PUT/DELETE）
  - 请求参数类型（Params/Query/Body 的 TypeScript 类型）
  - 返回值类型（`request<T>` 或 `ApiResponse<T>` 的泛型参数）

**从后端提取：**
- 读取 `server/src/modules/<module>/` 下的 controller 和 DTO：
  - 路由路径和方法（装饰器 `@Get` / `@Post` 等）
  - DTO 字段定义（`class XxxDto { }` 中的字段名、类型、装饰器）
  - 返回值类型（controller 方法返回类型）

### 步骤 2：逐接口对比

对每个接口，按以下维度逐项对比：

| 检查项 | 前端 | 后端 | 匹配？ |
|--------|------|------|:---:|
| URL 路径 | `/api/finance/xxx` | `@Controller('finance')` + `@Get('xxx')` | — |
| HTTP 方法 | `request.get()` | `@Get()` | — |
| 请求参数字段名 | `{ paymentId }` | `@Query('paymentId')` | — |
| 请求参数字段类型 | `number` | `@Type(() => Number)` | — |
| 响应字段名 | `data.totalAmount` | `{ totalAmount }` | — |
| 响应字段类型 | `number` | `number` | — |
| 响应字段必填 | `totalAmount: number` (必填) | `totalAmount?: number` (可选) | ❌ |

### 步骤 3：不匹配分类与处理

| 类型 | 示例 | 后果 | 自动修复？ |
|------|------|------|:---:|
| 路径不一致 | `/api/list` vs `/api/getList` | 404 请求失败 | ❌ 需确认 |
| 字段名不一致 | `createdAt` vs `create_time` | 数据丢失/undefined | ❌ 需确认 |
| 类型不一致 | `string` vs `number` | 运行时计算错误 | ⚠️ 以数据库为准 |
| 必填/可选不一致 | 前端必填 vs 后端可选 | 可能 null 导致崩 | ⚠️ 以后端为准 |
| 后端多了字段 | 后端有但前端类型没有 | 不影响功能 | 🟢 建议加上 |
| 前端多了字段 | 前端有但后端不返回 | 始终 undefined | 🟢 建议去掉 |

### 步骤 4：输出对齐报告

```
[API 联调检查报告]
- 检查接口数：N
- ✅ 完全匹配：M 个
- ❌ 不匹配：K 个
  - GET /api/xxx：前端参数 userId: string → 后端期望 userId: number
  - POST /api/yyy：前端响应缺少后端返回的 createdAt 字段
- 🟡 建议：J 项
```

## 自动修复规则

满足以下条件才能自动修复：

1. **类型不一致但方向安全**（如 `string → number` 且后端已有 `@Type(() => Number)`） → 同步前端类型
2. **前端多了字段** → 从类型定义中移除
3. **后端多了字段** → 添加到前端类型定义（标记为 `optional`）

不满足自动修复条件时，列出选项让用户选择。

## 边界

- 不支持 GraphQL 接口（需单独设计）
- 不检查请求/响应的业务逻辑正确性（这是 code-reviewer 的职责）
- 仅对比字段名、类型、必填/可选、路径、方法
