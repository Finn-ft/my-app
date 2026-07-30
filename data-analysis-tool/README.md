# 数据分析工具 Web 端

浏览器内的轻量级统计分析平台，覆盖 SPSS/R 常用功能。上传 Excel/CSV，即可完成全套统计分析。

## 快速启动

双击 `web/start.bat`，浏览器自动打开 http://localhost:5000

或终端运行：
```bash
cd web
pip install flask pandas numpy scipy statsmodels scikit-learn matplotlib openpyxl
python app.py
```

## 功能

### 17 种分析方法

| 方法 | 说明 |
|------|------|
| 描述统计 | 均值、标准差、直方图、箱线图、QQ图 |
| 假设检验 | t检验、ANOVA、Mann-Whitney U、Kruskal-Wallis |
| 关联分析 | Pearson、Spearman、Kendall + 热力图 |
| 回归分析 | 简单/多元线性回归 + 残差诊断 |
| 逻辑回归 | 系数表、OR值、混淆矩阵、ROC曲线 |
| 聚类与降维 | K-means、层次聚类、DBSCAN、PCA |
| 因子分析 | EFA、载荷矩阵、因子得分 |
| 异常检测 | Z-score、IQR、Isolation Forest |
| 正态性检验 | Shapiro-Wilk、K-S检验 |
| 时间序列 | 趋势分解、移动平均、自相关、季节性 |
| 卡方检验 | 独立性检验、拟合优度 + 列联表 |
| Friedman检验 | 非参数重复测量 + Wilcoxon |
| 信度分析 | Cronbach α、逐项统计 |
| 决策树 | 特征重要性、树形图 |
| 随机森林 | 特征重要性、OOB误差 |
| 协方差分析 | ANCOVA 调整均值 |
| 数据画像 | 一键质量报告 |

### 数据预处理
- 数据筛选（=、>、<、包含、为空、介于）
- 数据拆分（按分隔符 / 数值分箱）
- 派生列计算（数学表达式）
- 标准化/归一化（Z-score / Min-Max）
- 缺失值快速填充

### 其他
- 批量分析（多方法并行）
- R 语言脚本导出
- 分析历史记录
- Excel 数据导出 / PNG 图表下载

## 依赖

Python >= 3.9
Flask, pandas, numpy, scipy, statsmodels, scikit-learn, matplotlib, openpyxl
