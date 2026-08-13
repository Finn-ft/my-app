Add-Type -AssemblyName System.IO.Compression.FileSystem

# 加载润色映射
$map = @{
    0 = "基于需求-价格模型的酒店动态定价策略研究"
    1 = "一、研究背景与问题提出"
    2 = "随着在线旅游平台（OTA）与收益管理系统（RMS）的广泛应用，酒店行业已逐步从固定定价模式转向数据驱动的动态定价范式。该策略的核心思想在于：依据历史销售量、市场需求波动、季节性特征等多维因素，实时优化客房价格，从而实现期望收益的最大化。本研究要求以小组（4人）为单位，选取单一房型作为研究对象，在不计入固定成本（如人力薪酬、水电能耗等）的前提下，基于历史销售数据构建动态定价算法。数据可从公开渠道获取或依据合理假设自主构造，要求综合运用机器学习算法与运筹优化算法完成价格决策。"
    3 = "二、数据来源与预处理规范"
    4 = "2.1 数据内容：课题组需收集某一酒店连续三年的日度运营数据，核心字段至少应包括："
    5 = "    (a) 日期（年-月-日）"
    6 = "    (b) 当日该房型的成交价格（可采用平均每日房价 ADR 或实际成交单价）"
    7 = "    (c) 当日该房型的销售数量（已售出房间数）"
    8 = "    (d) （可选）辅助特征变量：星期属性、节假日标识、当地气象条件、竞争酒店价格指数等，用以提升模型预测精度"
    9 = "2.2 数据来源："
    10 = "    - 优先推荐采用公开基准数据集，例如 Kaggle 平台上的 Hotel Booking Demand、Synthetic Hotel Pricing Data 等"
    11 = "    - 若现有公开数据无法完全满足研究需求，允许基于合理假设构造模拟数据，但须在研究报告中详尽阐述数据生成逻辑，确保价格-销量之间呈现出符合经济学直觉的映射关系（线性或非线性均可）"
    12 = "2.3 数据预处理："
    13 = "    - 缺失值填补与异常值检测及处理"
    14 = "    - 将数据集划分为训练集与测试集，分别用于模型训练与定价策略的效果评估"
    15 = "三、问题建模与算法设计"
    16 = "问题一：线性需求函数下的最优定价决策"
    17 = "假定酒店客房销售量与定价之间满足线性需求关系，研究者需设计学习-优化耦合算法：首先利用历史数据训练销量预测模型，进而对未来连续14天的市场需求进行预测，在此基础上求解最优价格序列，使得总期望收益最大化。"
    18 = "问题二：非线性需求函数下的动态定价策略"
    19 = "放宽线性需求假设，允许价格-销量关系呈现任意非线性形态。研究者需设计能够捕捉复杂需求结构的学习算法，并构建允许价格随时间特征（季节周期、星期效应、节假日冲击等）自适应调整的动态定价策略。要求将本问题所得结果与问题一的线性模型进行定量对比，报告平均收入提升百分比等关键指标。"
    20 = "问题三：数学建模认知反思短文。基于本课题及以往数学建模学习与实践的亲身体验，撰写一篇不超过1500字的反思性短文，系统阐述数学建模的本质内涵、关键步骤、核心难点以及个人体会。该短文须作为正式章节纳入最终研究报告中。"
    21 = "四、研究成果提交规范"
    22 = "各小组须提交一份完整的研究报告（PDF 格式）及配套答辩演示文稿（PPT，限时10分钟），统一打包为 .zip 压缩文件。压缩包命名格式：组长姓名+组员姓名。"
    23 = "研究报告应遵循以下结构："
    24 = "1. 摘要：简明扼要地概述研究问题、所采用的方法论及主要实证结果"
    25 = "2. 数据说明："
    26 = "    - 数据来源与采集方式"
    27 = "    - 样本数据展示"
    28 = "    - 预处理流程（若使用模拟数据，须包含数据生成逻辑的完整推导）"
    29 = "3. 正文部分：两个问题的算法设计思路与完整算法呈现，以及建模体会反思短文"
    30 = "4. 分工说明：详列各成员承担的具体研究任务"
    31 = "5. 参考文献：列明数据来源、算法库及所引用的相关学术文献"
    32 = "五、学术诚信与提交时间节点"
    33 = "- 各小组须独立完成研究，严禁任何形式的组间抄袭行为"
    34 = "- 鼓励探索多种优化算法与学习算法的交叉组合，开展对比实验分析"
    35 = "- 提交截止时间安排："
    36 = "  第一轮：2026年4月26日中午12:00前，各组将成果提交至班级负责人"
    37 = "  第二轮：2026年4月26日午夜24:00前，班级负责人将本班全部小组文件汇总打包为 .zip"
    38 = "  最终提交至指定邮箱：jhtang@sspu.edu.cn"
    39 = ""
    40 = "预祝各课题组协作顺利，取得优秀研究成果！"
}

# 读取 document.xml
[xml]$docXml = Get-Content "E:\ai agent包\docx_tmp\word\document.xml" -Encoding UTF8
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
    
    # Keep first run, update its text
    $firstT = $runs[0].SelectSingleNode("w:t", $ns)
    if ($firstT) {
        $firstT.set_InnerText($newText)
    }
    
    # Remove all other runs from paragraph
    for ($r = $runs.Count - 1; $r -ge 1; $r--) {
        [void]$p.RemoveChild($runs[$r])
    }
    $modified++
}

Write-Host "Modified $modified paragraphs"

# Save modified XML
$docXml.Save("E:\ai agent包\docx_tmp\word\document.xml")

# Rebuild docx
$outPath = "E:\ai agent包\酒店动态定价题目_论文润色版.docx"
if (Test-Path $outPath) { Remove-Item $outPath -Force }

$tmpDir = "E:\ai agent包\docx_tmp"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($outPath, "Create")

Get-ChildItem $tmpDir -Recurse -File | ForEach-Object {
    $relativePath = $_.FullName.Substring($tmpDir.Length + 1) -replace '\\', '/'
    [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $relativePath)
}
$zip.Dispose()

Write-Host "Done: $outPath"

# Cleanup
Remove-Item $tmpDir -Recurse -Force
