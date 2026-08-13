---
name: prisma-migration
description: >
  数据库 Prisma Schema 变更后自动生成迁移文件、检查字段冲突与外键约束。
  Triggers: "建表" "改表" "加字段" "迁移" "migration" "schema改了" "数据库改了" "prisma migrate" "生成迁移",
  或者任何对 server/prisma/schema.prisma 的修改操作。
---

# Prisma 迁移工作流

当用户修改了 `server/prisma/schema.prisma` 或提到数据库变更时，强制执行此流程。

## 核心原则

```
没有迁移文件的 schema 变更 = 定时炸弹
生产环境没有 migration = 上线就炸
```

## 流程（4 步）

### 步骤 1：Schema 变更检测

读取 `server/prisma/schema.prisma`，对比 git diff，识别变更类型：

| 变更类型 | 检测方式 | 风险等级 |
|---------|---------|:---:|
| 新增 model | `git diff` 中出现新 `model XXX {}` | 🟢 低 |
| 新增字段 | 已存在 model 中出现新字段 | 🟢 低 |
| 删除字段 | 已存在字段消失 | 🔴 高（数据丢失） |
| 修改字段类型 | 字段类型变化 | 🔴 高（可能截断数据） |
| 修改关系 | `@relation` 变更 | 🔴 高（外键冲突） |
| 新增/删除枚举 | enum 定义变化 | 🟡 中 |
| 修改 @@id / @@unique | 约束变更 | 🟡 中 |

输出变更清单，标注风险等级。

### 步骤 2：冲突检查（强制）

对每个变更，检查以下潜在冲突：

**(a) 字段类型兼容性**
- `String` → `Int`：现有字符串数据能否转换？
- `Int` → `String`：安全但影响查询性能
- `optional` → `required`：现有 NULL 行是否会报错？

**(b) 外键约束冲突**
- 新增 `@relation` 是否指向已存在的 model？
- 被引用的字段是否有 `@unique` 或 `@@id`？
- 删除被引用的 model 是否还有其他表依赖它？

**(c) 命名冲突**
- 新字段名是否与已有字段重复？
- model 名称是否与 TypeScript/JavaScript 保留字冲突？

**(d) 索引/约束冲突**
- `@@unique` 字段组合是否可能违反现有数据？

发现 CRITICAL 冲突时立即报告，不自动执行。

### 步骤 3：生成迁移文件

```bash
cd server && npx prisma migrate dev --name <描述性名称> --create-only
```

迁移文件命名规范：
- `add_<model>_table` — 新增表
- `add_<field>_to_<model>` — 新增字段
- `remove_<field>_from_<model>` — 删除字段
- `change_<field>_type_in_<model>` — 修改字段类型
- `add_<model1>_<model2>_relation` — 新增关联

### 步骤 4：验证

```bash
cd server && npx prisma migrate status   # 检查迁移状态
cd server && npx prisma generate          # 重新生成 Prisma Client
cd server && npx tsc --noEmit             # 类型检查（确保 Prisma Client 类型正确）
```

全部通过后才能报告完成。

## 安全规则

1. **禁止 `prisma migrate dev` 不带 `--create-only`** — 先在审查后手动执行
2. **删除字段前必须确认数据备份** — 提醒用户 `git stash` 保存迁移前的 schema
3. **禁止在生产环境直接运行 migrate** — 提醒用户生产环境使用 `prisma migrate deploy`
4. **迁移文件必须纳入 git 版本控制** — `server/prisma/migrations/` 目录必须 commit

## 输出格式

完成后输出：
```
[Prisma 迁移完成]
- 变更摘要：X 个 model 新增 / Y 个字段变更 / Z 个关系变更
- 迁移文件：server/prisma/migrations/<timestamp>_<name>/
- SQL 预览：<关键 DDL 语句>
- 类型检查：✅ / ❌
```
