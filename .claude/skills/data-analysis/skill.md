---
name: data-analysis
description: >
  深层数据挖掘与分析。连接数据库与 Python 统计引擎，覆盖描述统计、假设检验（t/ANOVA）、
  关联分析（Pearson/Spearman）、逻辑回归、时间序列、聚类、PCA、异常检测等经典统计方法。
  Triggers: "数据分析" "分析数据" "统计分析" "方差分析" "ANOVA" "t检验" "回归分析"
  "逻辑回归" "相关性" "相关系数" "聚类分析" "PCA" "降维" "异常检测" "离群值"
  "时间序列" "趋势分析" "季节性" "数据分布" "残差诊断" "因子分析" "EFA" "主成分" "客群" "分群"
---

# 数据分析 Skill 工作流

连接数据库与 Python 统计引擎，在对话中完成从取数到分析的全流程。

## 核心约束

```
1. 不做业务话术翻译 — 输出原始统计结果（p-value、F-stat、R²、系数表）
2. 不修改数据库 — 只读 SELECT
3. 样本量 < 5 时警告 — 统计结果不可靠
4. 执行超时 120 秒 — 超时则终止并提示缩小范围
```

## Python 依赖

首次使用前，确认用户已安装：

```bash
pip install numpy scipy pandas statsmodels scikit-learn matplotlib seaborn
```

如果 `import` 失败，自动提示缺失的包和安装命令。

## 流程（6 步）

### 步骤 1：理解分析意图

从用户输入中提取：

| 要素 | 示例 |
|------|------|
| 数据源 | "财务数据" → finance 模块 |
| 字段 | "金额" → amount、"分类" → category |
| 方法 | "方差分析" → ANOVA、"有没有关系" → correlation |
| 时间范围 | "Q2" → 2026-04 到 2026-06 |
| 分组 | "按分类" → groupBy: category |
| 条件 | "只分析支出" → type=2 |

如果信息不全，逐项问清楚。每次只问一个问题。

### 步骤 2：数据探查

读取目标模块的：

1. **Prisma schema** — 确认表名、字段名、字段类型
2. **API 类型定义** — 确认前端已有哪些查询
3. **估算数据量** — 通过 COUNT 查询确认

输出数据探查摘要：
```
- 数据源：finance.transaction_record
- 可用字段：amount(Float), type(Int), category(String), transDate(DateTime)
- 数据量：约 300 条
- 时间跨度：2026-01-01 ~ 2026-07-27
```

### 步骤 3：方法匹配

根据分析目标匹配统计方法：

| 分析目标 | 数据类型要求 | 推荐方法 | 备选方案 | 结果可复用为 |
|----------|:----------:|---------|---------|:----------:|
| 比较两组均值 | 1 分类 + 1 连续 | 独立 t 检验 | Mann-Whitney U | — |
| 比较多组均值 | 1 分类(>2组) + 1 连续 | 单因素 ANOVA | Kruskal-Wallis | — |
| 多因素影响 | N 分类 + 1 连续 | 多因素 ANOVA | — | — |
| 两连续变量关系 | 2 连续 | Pearson r | Spearman ρ | — |
| 两分类变量关系 | 2 分类 | 卡方独立性检验 | — | — |
| 预测连续值 | 1+ 自变量 + 连续因变量 | 线性回归 / 多元回归 | — | — |
| 预测二分类 | 1+ 自变量 + 二值因变量 | 逻辑回归 | — | — |
| 发现趋势/周期 | 1 时间 + 1 连续 | 时间序列分解 | 移动平均 | — |
| 自然分组 | N 连续字段 | K-means 聚类 | 层次聚类 | ✅ 簇标签 |
| 降维 | N 连续字段 | PCA | t-SNE | ✅ 主成分得分 |
| 提取潜在因子 | N 连续字段 | 探索性因子分析(EFA) | — | ✅ 因子得分 |
| 找离群点 | 1+ 连续字段 | Z-score + IQR | Isolation Forest | ✅ 离群标签 |
| 基本统计特征 | 任意连续字段 | 描述统计 | — | — |

### 步骤 3.5：分析结果串联

上一步产出的中间结果可以直接作为后续分析的输入变量，形成分析链路。

#### 3.5.1 聚类结果 → 其他分析

聚类完成后，每个样本获得一个**簇标签**（cluster label，整数型分类变量）。该标签可用于：

| 下游分析 | 用法 | 典型场景 |
|----------|------|---------|
| ANOVA / Kruskal-Wallis | 簇标签作为分组变量，检验各簇在某指标上是否有显著差异 | "不同客群的消费金额有差异吗？" |
| 卡方检验 | 簇标签 vs 另一个分类变量 | "高/中/低价值客群与渠道来源有关吗？" |
| 逻辑回归 | 簇标签作为目标变量，探索"什么特征导致样本落入某簇" | "什么因素决定用户属于流失客群？" |
| 线性回归 | 簇标签作为 one-hot 编码的自变量 | "加入客群标签后，消费预测会变准吗？" |
| 描述统计 | 按簇分组输出各特征的均值/标准差/分布 | 画像：各客群的年龄、消费、活跃度特征 |

**Python 实现要点：**
```python
# 聚类后，簇标签挂回原始 DataFrame
df['cluster'] = kmeans.labels_

# 簇标签 → ANOVA
from scipy.stats import f_oneway
groups = [df[df['cluster'] == i]['amount'].values for i in range(n_clusters)]
f_stat, p_val = f_oneway(*groups)

# 簇标签 → 逻辑回归（目标变量）
from sklearn.linear_model import LogisticRegression
X = df[['age', 'income', 'frequency']]
y = df['cluster']
model = LogisticRegression().fit(X, y)
```

#### 3.5.2 因子分析 → 因子得分计算

探索性因子分析（EFA）从多个观测变量中提取潜在因子，输出每个样本的**因子得分**（factor score），可以将多个相关指标压缩为 1~2 个综合分数。

**因子得分用途：**

| 下游分析 | 用法 | 典型场景 |
|----------|------|---------|
| 线性回归 | 因子得分作为自变量或控制变量 | "控制了'社会经济地位'因子后，教育投入的效应还显著吗？" |
| 聚类分析 | 用因子得分代替原始高维数据进行聚类 | 减少多重共线性对 K-means 的干扰 |
| 相关分析 | 因子得分之间的 Pearson 相关 | "满意度因子 vs 忠诚度因子 有关联吗？" |
| 综合排名 | 加权因子得分 → 综合评分排序 | 供应商评估、信用评分、绩效排名 |

**Python 实现要点：**
```python
from sklearn.decomposition import FactorAnalysis
import numpy as np

# 1. 拟合因子模型
fa = FactorAnalysis(n_components=n_factors, rotation='varimax')
fa.fit(df[['q1_score', 'q2_score', 'q3_score', 'loyalty', 'satisfaction']])

# 2. 获取因子得分（每个样本在各因子上的分值）
factor_scores = fa.transform(df[['q1_score', 'q2_score', 'q3_score', 'loyalty', 'satisfaction']])
df['factor_quality'] = factor_scores[:, 0]      # 因子1："质量感知"
df['factor_loyalty'] = factor_scores[:, 1]      # 因子2："忠诚度"

# 3. 因子载荷矩阵 — 解释每个因子由哪些变量驱动
loadings = pd.DataFrame(
    fa.components_.T,
    columns=[f'Factor{i+1}' for i in range(n_factors)],
    index=['q1_score', 'q2_score', 'q3_score', 'loyalty', 'satisfaction']
)

# 4. 因子得分 → 加权综合评分（以方差解释率为权重）
variance_ratios = fa.explained_variance_ratio_  # 各因子方差解释率
df['composite_score'] = np.dot(factor_scores, variance_ratios)
```

#### 3.5.3 降维结果 → 其他分析

PCA / t-SNE 降维后的**主成分得分**（PC scores）是新的连续变量，可以替代原始高维数据输入到任何下游分析中。

**主成分得分用途：**

| 下游分析 | 用法 | 典型场景 |
|----------|------|---------|
| 聚类分析 | 用前 k 个 PC 代替原始变量做 K-means | 消除噪声维度干扰，聚类更稳定 |
| 线性/逻辑回归 | PC 得分作为自变量（降维回归 PCR） | 自变量高度相关时避免多重共线性 |
| 可视化 | 前 2~3 个 PC → 散点图 | 高维数据的二维投影，观察分组趋势 |
| 异常检测 | 用 PC 重构误差检测异常 | 重构误差大的样本 → 可能是异常点 |

**Python 实现要点：**
```python
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

# 1. 标准化 + PCA
X_scaled = StandardScaler().fit_transform(df[features])
pca = PCA(n_components=0.90)  # 保留 90% 方差
pc_scores = pca.fit_transform(X_scaled)

# 2. 主成分得分挂回 DataFrame
for i in range(pc_scores.shape[1]):
    df[f'PC{i+1}'] = pc_scores[:, i]

# 3. PC 得分 → K-means 聚类（降维后再聚类）
from sklearn.cluster import KMeans
kmeans = KMeans(n_clusters=3).fit(pc_scores)
df['cluster_from_pca'] = kmeans.labels_

# 4. PC 得分 → 回归（PCA Regression / PCR）
from sklearn.linear_model import LinearRegression
reg = LinearRegression().fit(pc_scores, df['target'])
```

#### 3.5.4 串联分析典型链路

```
原始数据
  → 描述统计（了解分布）
  → 离群检测（标记异常，决定是否剔除）
  → PCA 降维（N 维 → 3 维，保留 90% 方差）
  → K-means 聚类（用 PC1-PC3）
  → 簇标签回挂原始数据
  → ANOVA（簇 × 各原始指标）→ 客群画像
  → 逻辑回归（原始变量 → 簇标签）→ 客群判别规则
```

用户只需描述最终目标（如"给我的客户分群，然后告诉我每群有什么特征"），自动规划并执行上述链路。

### 步骤 4：生成 Python 脚本

用现有 `scripts/` 模块拼装脚本。如果某个模块的 `.py` 文件还不存在，直接生成内联脚本。

脚本模板必须包含：
```python
import json, sys
# 1. 数据库连接（从 .env 或参数读取 DATABASE_URL）
# 2. SQL 查询取数据 → pandas DataFrame
# 3. 数据清洗（缺失值、类型转换）
# 4. 执行分析方法
# 5. print(json.dumps(result))  # 结构化输出
```

**串联分析时的中间结果保存：** 当分析链路涉及多步（如降维→聚类→ANOVA），每步产出的中间列必须挂回 DataFrame：

```python
# 中间结果必须挂回 df，后续步骤才能复用
df['cluster_label'] = kmeans.labels_          # 聚类 → 簇标签列
df['factor_score'] = factor_scores[:, 0]       # 因子分析 → 因子得分列
df['PC1'] = pc_scores[:, 0]                    # PCA → 主成分得分列
df['is_outlier'] = outlier_labels               # 异常检测 → 离群标签列
```

所有中间结果列保留在 df 中，最终分析的 print 输出应包含这些派生列，确保整个链路可追溯。

### 步骤 5：执行分析

```bash
cd admin && python ../.claude/skills/data-analysis/scripts/run_analysis.py --config '<json>'
```

如果脚本执行失败：
- 检查 Python 版本（需要 ≥ 3.9）
- 检查依赖是否安装（import 报错 → 提示 pip install）
- 检查数据是否为空（空 DataFrame → 提示无数据）
- 其他错误 → 打印完整 traceback

### 步骤 6：输出结果

输出原始统计分析结果，保留统计学的专业格式：

**示例（ANOVA）：**
```
=== One-Way ANOVA: amount by category ===

Group Statistics:
  category    N     Mean     Std    Min    Max
  工资       12  8500.0  1200.5  7000   10500
  餐饮        8  1250.3   380.2   800    2100
  交通        5   450.0   120.8   300     650

ANOVA Table:
  Source        df     SS        MS       F       p-value
  category       2  4.52e+08  2.26e+08  78.43   < 0.001
  Residual      22  6.35e+07  2.89e+06

Effect Size: η² = 0.877 (large)

Post-hoc (Tukey HSD):
  comparison       diff      p-value   95% CI
  工资 vs 餐饮    7249.7    < 0.001   [5820.3, 8679.1]
  工资 vs 交通    8050.0    < 0.001   [6120.5, 9979.5]
  餐饮 vs 交通     800.3     0.412    [-920.1, 2520.7]

Signif. codes: *** < 0.001 | ** < 0.01 | * < 0.05 | . < 0.1
```

自动判断是否需要图表（残差 QQ 图、热力图、分布直方图等），生成 PNG → 用 Read 工具展示。

### 输出报告文件

分析完成后，将结果保存为 Markdown 文件：

```
docs/analysis/<YYYY-MM-DD>-<模块>-<方法>-报告.md
```

文件包含：
1. 分析元信息（数据源、样本量、方法、参数）
2. 原始统计输出文本
3. 关键表格（系数表、ANOVA 表、相关系数矩阵等）
4. 图表嵌入（PNG 路径）

完成后询问用户：
> "分析完成，是否需要下载图表图片或导出 PDF？"

## 安全规则

1. **只读操作** — 所有 SQL 查询必须为 SELECT，禁止 INSERT/UPDATE/DELETE/TRUNCATE
2. **敏感数据** — 如果字段名包含 password/secret/key/token，拒绝输出，改为 "****"
3. **数据量限制** — 单次查询不超过 100,000 行
4. **文件写入** — 只有 .py 脚本和 .md 报告可以写入，其他文件一律不写
