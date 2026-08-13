Add-Type -AssemblyName System.IO.Compression.FileSystem

# 润色映射
$map = @{}
$map[37] = "摘  要"
$map[38] = "随着在线旅游预订平台的广泛普及，酒店行业正加速从静态定价模式向数据驱动的动态定价范式转型，依据季节周期、节假日效应、竞品价格波动等多维因素实时调整客房售价，以实现收益最大化。"
$map[39] = "本研究聚焦酒店收益管理中的单一房型动态定价问题，在不计入固定成本的条件下，基于历史销售数据构建价格决策算法。数据源选自 Kaggle 公开数据集，经特征筛选后保留日均价（ADR）、竞品价格、季节属性、节假日标识等关键变量，并通过时间特征工程（提取星期、月份、周末标识）与缺失值处理完成数据预处理。"
$map[40] = "在此基础上，分别构建线性需求模型与非线性需求模型，对需求函数进行参数估计与销量预测。进一步将预测结果嵌入「价格→需求→收益」的决策链路，并引入优化框架，求解未来14天内的最优动态定价序列。"
$map[41] = "实证结果表明，非线性需求模型在总收益指标上相较于线性模型实现了显著提升，验证了引入多因素非线性交互对酒店动态定价策略的优化价值。"
$map[47] = "数据来源"
$map[49] = "经数据清洗与特征筛选后，保留核心变量用于后续建模，部分冗余字段未纳入分析。"
$map[52] = "数据预处理"
$map[53] = "首先剔除日均价为零的异常记录，数据量由771条缩减至768条。"
$map[54] = "随后利用 Python 进行特征工程，从原始日期字段中提取星期、月份及周末标识等时间特征，以增强模型的时序感知能力。同时将文字型季节变量编码为数值型，使其能够被模型直接计算。"
$map[55] = "具体实现代码如下："
$map[284] = "结  语"
$map[285] = "数学建模的本质在于运用数学语言对现实问题进行抽象化描述——以实际观测数据为基础，通过系统分析构建数学模型，再将模型结论回置到现实情境中进行验证与迭代修正。它在抽象的数学理论与具体的实际应用之间，承担着关键的转化桥梁作用。"
$map[286] = "在本研究中，我们基于酒店历史销售数据，制定未来14天的动态定价策略，以期最大化客房收益。现实情境中，酒店不同时段的销售量受到价格水平、季节周期、节假日分布、竞品酒店定价等多种因素的交叉影响，各变量之间呈现出错综复杂的关联结构。数学建模的核心任务即是识别关键影响因素，厘清因变量与自变量之间的定量关系。问题一中，我们首先假设销量与价格之间满足线性关系，构建了一个涵盖价格、季节、假日等变量的多元回归模型，以直观量化各因素对实际销量的影响方向与强度，并据此进行预测与最优定价求解。尽管该模型是对复杂现实的高度简化，但仍为定价决策提供了具有参考价值的定量依据。"
$map[287] = "总结本次建模实践，其关键步骤可归纳如下："
$map[288] = "首先，在明确研究目标（收益最大化）之后，系统分析可能影响最终收益的候选因素，并做出初步假设。例如，问题一假定销量与价格呈线性相关。此阶段的核心难点在于变量的选择——选取哪些变量进入模型，将直接影响建模结果的可信度与解释力。"
$map[289] = "其次，将选定的变量关系转化为数学表达式。本研究中，我们将销量设为因变量，价格设为自变量，采用线性回归进行参数估计（可使用 R 语言或 SPSS 等工具实现）。得到回归方程后，需对模型进行合理性诊断。我们发现，仅以价格作为单一解释变量的模型过于简化，与实际市场行为存在显著偏差。"
$map[290] = "因此，在问题二中进一步丰富模型结构，引入更多外部影响因素（价格、季节、假日、周末等），使模型更贴近真实市场环境。模型建立后并非一步到位：在问题一中，我们通过检验残差图的随机性与决定系数 R² 的合理性来诊断模型质量；若预测误差偏大，则表明模型精度不足，需重新筛选自变量并迭代优化。最终，模型给出的价格方案须能够实际指导决策，实现真正的动态自适应调整。数学建模绝非一次性工具，而是一个持续迭代更新、以切实解决现实问题为导向的可靠方法论框架。"
$map[291] = "当然，这一过程远非一帆风顺。实践中，模型输出的结果常常与初始直觉相悖，甚至可能颠覆既有判断。例如，在问题一中，我们最初直觉地认为价格越低则销量越高，但回归分析显示，在某些时段内价格对销量的影响并不显著，反而是节假日因素占据了主导地位。此外，我们最初假设销量与价格满足线性关系，但后续分析表明该假设过于理想化——现实中可能存在价格敏感区间，一旦超过某个临界阈值，销量的变化规律将呈现完全不同的形态。这使我们深刻认识到：建模过程中的每一项假设都必须审慎对待，否则其结果可能对实际决策产生误导。因此，数学建模必须坚持以数据为导向，而非以主观直觉替代客观分析。一个优秀的模型，应当在合理简化的前提下，尽可能保留问题的关键特征。"
$map[293] = "文献综述"

# 读取 document.xml
[xml]$docXml = Get-Content "E:\ai agent包\docx_tmp2\word\document.xml" -Encoding UTF8
$ns = New-Object System.Xml.XmlNamespaceManager($docXml.NameTable)
$ns.AddNamespace("w","http://schemas.openxmlformats.org/wordprocessingml/2006/main")

$paragraphs = $docXml.SelectNodes("//w:p", $ns)
$modified = 0

for ($i = 0; $i -lt $paragraphs.Count; $i++) {
    if (-not $map.ContainsKey($i)) { continue }
    $newText = $map[$i]
    $p = $paragraphs[$i]
    $runs = $p.SelectNodes("w:r", $ns)
    
    if ($runs.Count -eq 0) { continue }
    
    # Preserve all runs but replace text content
    # Strategy: put all text in first run, clear others
    $firstT = $runs[0].SelectSingleNode("w:t", $ns)
    if ($firstT) {
        $firstT.set_InnerText($newText)
    }
    
    # Clear text from remaining runs
    for ($r = 1; $r -lt $runs.Count; $r++) {
        $tNodes = $runs[$r].SelectNodes("w:t", $ns)
        foreach ($tNode in $tNodes) {
            $tNode.set_InnerText("")
        }
    }
    $modified++
}

Write-Host "Modified $modified paragraphs"

# Save
$docXml.Save("E:\ai agent包\docx_tmp2\word\document.xml")

# Rebuild docx
$outPath = "E:\ai agent包\酒店动态定价_论文润色版.docx"
if (Test-Path $outPath) { Remove-Item $outPath -Force }

$tmpDir = "E:\ai agent包\docx_tmp2"
$zip = [System.IO.Compression.ZipFile]::Open($outPath, "Create")

Get-ChildItem $tmpDir -Recurse -File | ForEach-Object {
    $relativePath = $_.FullName.Substring($tmpDir.Length + 1) -replace '\\', '/'
    [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $relativePath)
}
$zip.Dispose()

Write-Host "Done: $outPath"

# Cleanup
Remove-Item $tmpDir -Recurse -Force
