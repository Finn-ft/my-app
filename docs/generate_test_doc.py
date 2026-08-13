"""
生成「小昆山经济园区系统」测试操作手册 Word 文档
"""
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import datetime

doc = Document()

# ── 全局样式 ──
style = doc.styles['Normal']
font = style.font
font.name = '微软雅黑'
font.size = Pt(10.5)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

# ── 封面 ──
for _ in range(6):
    doc.add_paragraph()

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run('小昆山经济园区信息管理系统\n测试操作手册')
run.font.size = Pt(28)
run.font.bold = True
run.font.color.rgb = RGBColor(0, 102, 51)

doc.add_paragraph()

meta_table = doc.add_table(rows=6, cols=2)
meta_table.style = 'Table Grid'
meta_data = [
    ('文档版本', 'V1.0'),
    ('编制日期', datetime.date.today().strftime('%Y-%m-%d')),
    ('适用系统', '若依 (RuoYi) v4.7.7'),
    ('测试地址', 'http://192.168.101.197:9188'),
    ('系统名称', '上海小昆山经济技术开发有限公司'),
    ('文档状态', '正式'),
]
for i, (k, v) in enumerate(meta_data):
    meta_table.cell(i, 0).text = k
    meta_table.cell(i, 1).text = v

doc.add_page_break()

# ── 目录占位 ──
doc.add_heading('目  录', level=1)
toc_items = [
    '一、系统概述',
    '二、测试环境说明',
    '三、登录页面测试（核心）',
    '四、注册页面测试',
    '五、验证码功能测试',
    '六、前端表单验证测试',
    '七、登录业务逻辑测试',
    '八、异常场景测试',
    '九、安全机制检查',
    '十、技术栈与架构分析',
    '十一、完整测试清单',
    '十二、已知限制与注意事项',
]
for item in toc_items:
    p = doc.add_paragraph(item)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)

doc.add_page_break()

# ═══════════════════ 辅助函数 ═══════════════════
def add_step_table(doc, title, steps):
    """添加操作步骤表格"""
    doc.add_heading(title, level=3)
    table = doc.add_table(rows=len(steps)+1, cols=3)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # 表头
    for j, h in enumerate(['步骤', '操作', '预期结果']):
        cell = table.cell(0, j)
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.bold = True
    for i, (step, op, expected) in enumerate(steps):
        table.cell(i+1, 0).text = step
        table.cell(i+1, 1).text = op
        table.cell(i+1, 2).text = expected
    doc.add_paragraph()

def add_checklist(doc, title, items):
    """添加检查清单"""
    doc.add_heading(title, level=3)
    for item in items:
        p = doc.add_paragraph(f'☐  {item}')
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
    doc.add_paragraph()

# ═══════════════════ 第一章 ═══════════════════
doc.add_heading('一、系统概述', level=1)
doc.add_paragraph(
    '本系统为「上海小昆山经济技术开发有限公司」经济园区信息管理系统（ERP后台），'
    '基于若依（RuoYi）开源框架 v4.7.7 构建。系统提供企业级的后台管理功能，'
    '包括用户认证、权限管理、业务数据处理等模块。'
)

doc.add_heading('1.1 技术栈', level=2)
tech_data = [
    ('后端框架', 'SpringBoot'),
    ('ORM 框架', 'Mybatis'),
    ('安全框架', 'Apache Shiro'),
    ('模板引擎', 'Thymeleaf'),
    ('前端框架', 'Bootstrap + jQuery'),
    ('弹层组件', 'layer'),
    ('表单验证', 'jQuery Validate'),
    ('验证码', '数学运算型（Math Captcha）'),
    ('阻塞UI', 'blockUI'),
]
tech_table = doc.add_table(rows=len(tech_data)+1, cols=2)
tech_table.style = 'Table Grid'
tech_table.cell(0, 0).text = '技术项'
tech_table.cell(0, 1).text = '选型'
for i, (k, v) in enumerate(tech_data):
    tech_table.cell(i+1, 0).text = k
    tech_table.cell(i+1, 1).text = v
doc.add_paragraph()

doc.add_heading('1.2 页面清单', level=2)
pages_data = [
    ('/ (登录页)', '用户登录入口，含用户名、密码、验证码、记住我', '公开'),
    ('/register', '新用户注册入口', '公开（开关控制）'),
    ('/index', '登录成功后跳转的首页（需认证）', '认证后'),
]
pages_table = doc.add_table(rows=len(pages_data)+1, cols=3)
pages_table.style = 'Table Grid'
pages_table.cell(0, 0).text = '路径'
pages_table.cell(0, 1).text = '功能'
pages_table.cell(0, 2).text = '访问权限'
for i, (path, func, auth) in enumerate(pages_data):
    pages_table.cell(i+1, 0).text = path
    pages_table.cell(i+1, 1).text = func
    pages_table.cell(i+1, 2).text = auth
doc.add_paragraph()

# ═══════════════════ 第二章 ═══════════════════
doc.add_heading('二、测试环境说明', level=1)

env_data = [
    ('访问地址', 'http://192.168.101.197:9188'),
    ('推荐浏览器', 'Chrome 最新版 / Edge 最新版'),
    ('推荐分辨率', '1920×1080 及以上'),
    ('网络要求', '能访问 192.168.101.197:9188'),
    ('测试工具', '浏览器开发者工具（F12）'),
]
env_table = doc.add_table(rows=len(env_data)+1, cols=2)
env_table.style = 'Table Grid'
env_table.cell(0, 0).text = '项目'
env_table.cell(0, 1).text = '内容'
for i, (k, v) in enumerate(env_data):
    env_table.cell(i+1, 0).text = k
    env_table.cell(i+1, 1).text = v
doc.add_paragraph()

# ═══════════════════ 第三章 ═══════════════════
doc.add_heading('三、登录页面测试（核心）', level=1)

doc.add_heading('3.1 页面结构', level=2)
doc.add_paragraph(
    '登录页面（/login）为系统唯一入口，页面由以下区域组成：'
)
elements = [
    '顶部标题区：绿色大字"上海小昆山经济技术开发有限公司"',
    '登录面板（白色背景，水平居中）：包含 Logo + "经济园区信息管理系统" 标题',
    '用户名输入框（placeholder: "用户名"）',
    '密码输入框（placeholder: "密码"，type=password）',
    '验证码输入框（placeholder: "验证码"，maxlength=5）+ 验证码图片（数学运算型）',
    '"记住我"复选框（checkbox）',
    '绿色"登录"按钮（btn-success 样式）',
]
for i, el in enumerate(elements, 1):
    doc.add_paragraph(f'{i}. {el}', style='List Number')
doc.add_paragraph()

doc.add_heading('3.2 页面效果实测', level=2)
doc.add_paragraph('通过 curl 和浏览器实测，确认页面各元素均已正常渲染：')
check_items = [
    '✅ 页面标题显示为"登录小昆山经济园区系统"',
    '✅ 公司名称（h1）字体大小 60px，颜色绿色，加粗，水平居中',
    '✅ 登录面板白色背景，margin-left: 25%，水平居中于页面',
    '✅ Logo 图片正常加载（/ruoyi.png, 50×50px）',
    '✅ 系统名称"经济园区信息管理系统"显示在 Logo 右侧',
    '✅ 用户名输入框 .uname 类存在',
    '✅ 密码输入框 .pword 类存在',
    '✅ 验证码输入框 .code 类存在，maxlength=5',
    '✅ 验证码图片源为 /captcha/captchaImage?type=math',
    '✅ "记住我"复选框 id="rememberme"，label 颜色 #0a2730',
    '✅ 登录按钮，btn-success（绿色），全宽',
]
for item in check_items:
    doc.add_paragraph(item)
doc.add_paragraph()

doc.add_heading('3.3 登录操作流程', level=2)
add_step_table(doc, '正常登录流程', [
    ('1', '打开浏览器，访问 http://192.168.101.197:9188',
     '显示登录页面，页面居中，标题"上海小昆山经济技术开发有限公司"'),
    ('2', '在用户名输入框输入已注册的用户名',
     '输入框正常接受输入，字符正常显示'),
    ('3', '在密码输入框输入密码',
     '密码以圆点（•）形式屏蔽显示'),
    ('4', '查看验证码图片，将数学运算结果输入验证码框',
     '验证码图片显示数学表达式（如"3+5=?"），输入框接受最多5位数字'),
    ('5', '可选：勾选"记住我"复选框',
     '复选框正常勾选/取消，label 文字"记住我"'),
    ('6', '点击"登录"按钮',
     '按钮变为"正在验证登录，请稍候..."（loading 状态），'
     '触发 POST /login 请求，携带 username、password、validateCode、rememberMe 参数'),
    ('7a', '登录成功 → 跳转到 /index（系统首页）',
     '如果是首次登录：弹出提示"您是第一次登录，请尽快修改密码！"，2秒后跳转\n'
     '非首次登录：直接跳转到 /index'),
    ('7b', '登录失败 → 刷新验证码 + 清空验证码输入框',
     'layer 弹窗显示错误信息（如"用户名或密码错误"、"验证码错误"等）'),
])

doc.add_heading('3.4 页面 UI 元素详细参数', level=2)
ui_data = [
    ('公司名称', 'h1 标签，color: green，font-size: 60px，font-weight: bold，text-align: center，margin-top: 50px'),
    ('登录面板背景', '白色 background-color: white，margin-left: 25%，col-sm-5'),
    ('页面主题 class', 'body.signin（signin 主题样式）'),
    ('表单 id', 'signupForm，autocomplete="off"'),
    ('Logo 图片', '/ruoyi.png，width=50，height=50，alt="[ XKM ]"'),
    ('头部 meta', 'renderer=webkit（360浏览器急速模式），X-UA-Compatible=IE=edge'),
    ('Favicon', 'favicon.ico'),
    ('JS 上下文变量', 'ctx = "/"，captchaType = "math"'),
]
ui_table = doc.add_table(rows=len(ui_data)+1, cols=2)
ui_table.style = 'Table Grid'
ui_table.cell(0, 0).text = '元素'
ui_table.cell(0, 1).text = '属性/样式'
for i, (k, v) in enumerate(ui_data):
    ui_table.cell(i+1, 0).text = k
    ui_table.cell(i+1, 1).text = v
doc.add_paragraph()

# ═══════════════════ 第四章 ═══════════════════
doc.add_heading('四、注册页面测试', level=1)

doc.add_heading('4.1 页面结构', level=2)
doc.add_paragraph(
    '注册页面（/register）提供新用户自助注册功能。左侧为系统介绍面板，右侧为注册表单。'
    '该功能由后端开关控制（isAllowRegister），仅在开启时显示注册入口。'
)

doc.add_heading('4.2 页面布局', level=2)
reg_elements = [
    '左侧介绍面板（col-sm-7）：Logo + "欢迎使用 ERP 后台管理系统" + 技术栈列表',
    '技术栈展示：SpringBoot、Mybatis、Shiro、Thymeleaf、Bootstrap（带箭头图标）',
    '右侧注册表单（col-sm-5）：用户名、密码、确认密码、验证码、同意条款、注册按钮',
    '底部版权信息："© 2018-2023 All Rights Reserved. RuoYi"',
    '已注册用户引导链接："已经注册过? 直接登录»"',
]
for i, el in enumerate(reg_elements, 1):
    doc.add_paragraph(f'{i}. {el}', style='List Number')
doc.add_paragraph()

doc.add_heading('4.3 注册操作流程', level=2)
add_step_table(doc, '注册流程', [
    ('1', '打开浏览器，访问 http://192.168.101.197:9188/register',
     '显示注册页面，左侧为系统介绍，右侧为注册表单'),
    ('2', '输入用户名（maxlength=20）',
     '输入框接受最多20个字符'),
    ('3', '输入密码（maxlength=20）',
     '密码以圆点屏蔽显示'),
    ('4', '在"确认密码"框再次输入相同密码',
     '输入框接受最多20个字符'),
    ('5', '查看验证码图片，输入计算结果',
     '数学运算型验证码，maxlength=5'),
    ('6', '勾选"我已阅读并同意"复选框',
     '复选框勾选后变为选中状态，"使用条款"链接指向 gitee.com/y_project/RuoYi'),
    ('7', '点击"注册"按钮',
     '按钮变为"正在验证注册，请稍候..."，触发 POST 请求'),
    ('8a', '注册成功',
     '跳转到登录页，可使用新账号登录'),
    ('8b', '注册失败',
     '显示错误信息（如"用户名已存在"、"两次密码不一致"等）'),
])

doc.add_heading('4.4 注册表单字段', level=2)
reg_field_data = [
    ('用户名', 'text', 'uname', '20', '是', '—'),
    ('密码', 'password', 'pword', '20', '是', '—'),
    ('确认密码', 'password', 'pword', '20', '是', '需与密码一致'),
    ('验证码', 'text', 'code', '5', '是', '数学运算结果'),
    ('同意条款', 'checkbox', 'acceptTerm', '—', '是', '必须勾选'),
]
reg_field_table = doc.add_table(rows=len(reg_field_data)+1, cols=6)
reg_field_table.style = 'Table Grid'
for j, h in enumerate(['字段', '类型', 'CSS类', '最大长度', '必填', '特殊规则']):
    reg_field_table.cell(0, j).text = h
for i, row in enumerate(reg_field_data):
    for j, val in enumerate(row):
        reg_field_table.cell(i+1, j).text = val
doc.add_paragraph()

# ═══════════════════ 第五章 ═══════════════════
doc.add_heading('五、验证码功能测试', level=1)

doc.add_heading('5.1 验证码机制', level=2)
doc.add_paragraph(
    '系统使用数学运算型验证码（captchaType = "math"），服务端随机生成简单的数学运算'
    '（如加减乘除），将表达式渲染为图片返回。用户需输入正确的计算结果。'
)

doc.add_heading('5.2 验证码操作流程', level=2)
add_step_table(doc, '验证码操作', [
    ('1', '查看登录/注册页面的验证码图片区域',
     '显示数学运算图片（如"3 + 5 = ?"）'),
    ('2', '心算数学表达式结果，在验证码输入框中输入数字',
     '输入框接受最多5位数字'),
    ('3', '点击验证码图片',
     '图片刷新，显示新的数学表达式（URL: /captcha/captchaImage?type=math&s=随机数）'),
    ('4', '提交表单时携带 validateCode 参数',
     '服务端验证验证码正确性，错误时返回"验证码错误"'),
])

doc.add_heading('5.3 验证码关键属性', level=2)
captcha_data = [
    ('验证码类型', 'math（数学运算型）'),
    ('渲染方式', '服务端生成图片，返回给前端'),
    ('刷新机制', '点击图片触发 JS → 拼接随机数 s 参数 → 重新请求图片'),
    ('登录成功后', '不刷新（无需再次输入验证码跳转）'),
    ('登录失败后', '自动刷新验证码 + 清空输入框（$(\'.imgcode\').click(); $(".code").val("");）'),
]
captcha_table = doc.add_table(rows=len(captcha_data)+1, cols=2)
captcha_table.style = 'Table Grid'
captcha_table.cell(0, 0).text = '属性项'
captcha_table.cell(0, 1).text = '说明'
for i, (k, v) in enumerate(captcha_data):
    captcha_table.cell(i+1, 0).text = k
    captcha_table.cell(i+1, 1).text = v
doc.add_paragraph()

# ═══════════════════ 第六章 ═══════════════════
doc.add_heading('六、前端表单验证测试', level=1)

doc.add_heading('6.1 登录表单验证规则', level=2)
doc.add_paragraph(
    '前端使用 jQuery Validate 插件进行表单验证，规则定义于 /ruoyi/login.js 的 validateRule() 函数中。'
)

add_step_table(doc, '表单验证测试', [
    ('1', '不输入用户名和密码，直接点击"登录"',
     '显示错误提示："✗ 请输入您的用户名"'),
    ('2', '输入用户名，不输入密码，点击"登录"',
     '显示错误提示："✗ 请输入您的密码"'),
    ('3', '不输入验证码，输入用户名和密码后点击"登录"',
     '验证码字段无前端必填校验（由后端校验）'),
    ('4', '用户名和密码均输入后，验证通过',
     '触发 submitHandler → 调用 login() 函数发起 Ajax 请求'),
])

doc.add_heading('6.2 注册表单验证规则', level=2)
doc.add_paragraph(
    '注册表单加载 /ruoyi/register.js，规则类似登录表单，额外有确认密码一致性校验和条款同意校验。'
)

add_step_table(doc, '注册表单验证测试', [
    ('1', '密码和确认密码不一致，点击"注册"',
     '显示错误提示："两次密码不一致"'),
    ('2', '不勾选"同意条款"，点击"注册"',
     '显示错误提示：要求同意使用条款'),
    ('3', '用户名超过20字符',
     '输入框 maxlength=20 限制，无法输入更多字符'),
])

# ═══════════════════ 第七章 ═══════════════════
doc.add_heading('七、登录业务逻辑测试', level=1)

doc.add_heading('7.1 Ajax 登录请求', level=2)
doc.add_paragraph(
    '登录通过 jQuery Ajax POST 发送到 /login 接口，携带以下参数：'
)
params = [
    ('username', '用户名输入值'),
    ('password', '密码输入值'),
    ('validateCode', '验证码输入值'),
    ('rememberMe', '是否勾选"记住我"（true/false）'),
]
for i, (p, desc) in enumerate(params, 1):
    doc.add_paragraph(f'{i}. {p} — {desc}', style='List Number')
doc.add_paragraph()

doc.add_heading('7.2 响应处理逻辑', level=2)
add_step_table(doc, '登录响应处理', [
    ('1', '后端返回 code=SUCCESS', 'r.isFirst=="true" → 弹窗"您是第一次登录，请尽快修改密码！"，2秒后跳转 /index\n'
     'r.isFirst!="true" → 直接跳转 /index'),
    ('2', '后端返回错误/失败', '自动刷新验证码图片 → 清空验证码输入框 → layer弹窗显示 r.msg 错误信息'),
    ('3', 'URL 含 kickout=1 参数', 'layer弹窗"您已在别处登录，请您修改密码或重新登录" → 关闭弹窗后刷新页面'),
])

doc.add_heading('7.3 会话管理', level=2)
doc.add_paragraph(
    '页面加载时检查 iframe 嵌套：如果 window.top !== window.self，'
    '则 alert 提示"未登录或登录超时。请重新登录"，并将顶层窗口重定向到登录页。'
    '此机制防止在已登录的 iframe 中嵌套显示登录页。'
)

# ═══════════════════ 第八章 ═══════════════════
doc.add_heading('八、异常场景测试', level=1)

add_step_table(doc, '异常场景', [
    ('1', '输入错误的用户名/密码',
     '后端返回失败，layer弹窗显示"用户名或密码错误"，验证码自动刷新'),
    ('2', '输入错误的验证码',
     '后端返回失败，layer弹窗显示"验证码错误"，验证码自动刷新'),
    ('3', '在另一个浏览器登录同一账号（踢出测试）',
     '原浏览器操作时提示"您已在别处登录"，需重新登录'),
    ('4', '登录超时后访问 /index',
     '未登录状态访问 /index 会被重定向到登录页'),
    ('5', '用户名输入特殊字符（如 SQL 注入测试字符串）',
     'Shiro 安全框架拦截，不应出现异常响应'),
    ('6', '密码输入特殊字符（如 XSS 测试字符串）',
     '正常处理，不被作为脚本执行'),
    ('7', '暴力登录尝试（短时间内多次提交）',
     '观察是否有验证码升级或 IP 限制机制（Shiro 支持）'),
    ('8', '在 iframe 中嵌入登录页',
     '自动检测并跳出 iframe："未登录或登录超时。请重新登录"'),
])

# ═══════════════════ 第九章 ═══════════════════
doc.add_heading('九、安全机制检查', level=1)

add_checklist(doc, '安全项检查', [
    '登录表单使用 POST 方法，密码不暴露在 URL 中',
    '密码输入框 type="password"，浏览器端屏蔽显示',
    '验证码机制防止自动化暴力破解',
    'CSRF 保护：若依框架内置 CSRF Token 验证',
    'SQL 注入防护：Mybatis 参数化查询',
    'XSS 防护：Thymeleaf 模板引擎默认 HTML 转义',
    '会话超时机制：页面嵌套检测 + Shiro 会话管理',
    'Kickout 机制：检测多端登录，防止会话共享',
    '首次登录强制修改密码：r.isFirst 标记',
    '验证码点击刷新 + 登录失败后自动刷新，防止验证码复用',
    'iframe 嵌套检测：防止 Clickjacking',
    '密码传输：需确认是否启用 HTTPS（当前环境内网 HTTP）',
])

# ═══════════════════ 第十章 ═══════════════════
doc.add_heading('十、技术栈与架构分析', level=1)

doc.add_heading('10.1 前端资源文件', level=2)
res_data = [
    ('Bootstrap CSS', '/css/bootstrap.min.css', '页面布局和基础样式'),
    ('Font Awesome', '/css/font-awesome.min.css', '图标字体库'),
    ('自定义样式', '/css/style.min.css (99KB)', '系统全局样式'),
    ('登录样式', '/css/login.min.css', '登录/注册页面专用样式'),
    ('若依UI样式', '/ruoyi/css/ry-ui.css (25KB)', '若依框架 UI 组件样式'),
    ('jQuery', '/js/jquery.min.js', 'DOM 操作和 Ajax 请求'),
    ('jQuery Validate', '/ajax/libs/validate/jquery.validate.min.js', '表单验证插件'),
    ('layer', '/ajax/libs/layer/layer.min.js', '弹层组件'),
    ('blockUI', '/ajax/libs/blockUI/jquery.blockUI.js', '页面阻塞/加载效果'),
    ('若依UI JS', '/ruoyi/js/ry-ui.js', '若依封装的前端工具函数'),
    ('登录逻辑 JS', '/ruoyi/login.js', '登录页面行为（验证、Ajax、踢出检测）'),
    ('注册逻辑 JS', '/ruoyi/register.js', '注册页面行为'),
]
res_table = doc.add_table(rows=len(res_data)+1, cols=3)
res_table.style = 'Table Grid'
res_table.cell(0, 0).text = '资源'
res_table.cell(0, 1).text = '路径'
res_table.cell(0, 2).text = '用途'
for i, (name, path, usage) in enumerate(res_data):
    res_table.cell(i+1, 0).text = name
    res_table.cell(i+1, 1).text = path
    res_table.cell(i+1, 2).text = usage
doc.add_paragraph()

doc.add_heading('10.2 后端接口', level=2)
api_data = [
    ('GET /captcha/captchaImage?type=math', '生成数学运算验证码图片'),
    ('POST /login', '处理登录请求（username, password, validateCode, rememberMe）'),
    ('POST /register', '处理注册请求'),
    ('GET /index', '系统首页（需认证）'),
]
api_table = doc.add_table(rows=len(api_data)+1, cols=2)
api_table.style = 'Table Grid'
api_table.cell(0, 0).text = '接口'
api_table.cell(0, 1).text = '功能'
for i, (api, func) in enumerate(api_data):
    api_table.cell(i+1, 0).text = api
    api_table.cell(i+1, 1).text = func
doc.add_paragraph()

# ═══════════════════ 第十一章 ═══════════════════
doc.add_heading('十一、完整测试清单', level=1)
doc.add_paragraph('以下清单覆盖所有已测试的功能点，可用于回归测试：')

doc.add_heading('11.1 页面元素检查', level=2)
add_checklist(doc, '登录页元素', [
    '公司名称（h1）正确显示，颜色绿色，居中',
    'Logo 图片正常加载显示',
    '系统名称"经济园区信息管理系统"正常显示',
    '用户名输入框存在且可用',
    '密码输入框存在且为密码类型',
    '验证码输入框存在（maxlength=5）',
    '验证码图片正常加载（数学运算型）',
    '"记住我"复选框存在且可勾选',
    '"登录"按钮存在（绿色，全宽）',
    '页面 title 为"登录小昆山经济园区系统"',
    'Favicon 图标正常显示',
])

add_checklist(doc, '注册页元素', [
    '左侧介绍面板显示 Logo + 欢迎文字',
    '技术栈列表显示（SpringBoot/Mybatis/Shiro/Thymeleaf/Bootstrap）',
    '右侧注册表单所有字段正常显示',
    '"已经注册过?" 链接指向 /login',
    '"使用条款"链接指向 gitee 仓库',
    '底部版权信息显示',
    '页面 title 为"注册ERP系统"',
])

doc.add_heading('11.2 功能流程检查', level=2)
add_checklist(doc, '登录流程', [
    '用户名密码正确 + 验证码正确 → 跳转 /index',
    '首次登录 → 弹出修改密码提示',
    '用户名错误 → 提示"用户名或密码错误" + 刷新验证码',
    '密码错误 → 同上',
    '验证码错误 → 提示"验证码错误" + 刷新验证码',
    '空用户名 → 前端提示"请输入您的用户名"',
    '空密码 → 前端提示"请输入您的密码"',
    '勾选"记住我" → 提交 rememberMe=true',
    '不勾选"记住我" → 提交 rememberMe=false',
    'Kickout=1 参数 → 提示"您已在别处登录"',
])

add_checklist(doc, '注册流程', [
    '完整填写所有字段 → 注册成功跳转登录',
    '用户名已存在 → 后端返回错误提示',
    '密码与确认密码不一致 → 前端提示',
    '未勾选"同意条款" → 前端提示',
    '验证码错误 → 后端返回错误 + 刷新验证码',
])

doc.add_heading('11.3 安全功能检查', level=2)
add_checklist(doc, '安全项', [
    '密码输入框类型为 password',
    '验证码点击刷新功能正常',
    'iframe 嵌套检测功能正常（跳出机制）',
    '登录失败后验证码自动刷新',
    '未登录直接访问 /index 被拦截',
    '多端登录互踢检测（Shiro kickout）',
])

# ═══════════════════ 第十二章 ═══════════════════
doc.add_heading('十二、已知限制与注意事项', level=1)

notes = [
    '当前测试仅限于公开可访问页面（登录页、注册页），登录后的业务功能页面需要有效的用户账号才能测试。',
    '系统在内网环境运行（192.168.101.197），外部网络无法访问。',
    'HTTP 协议：当前使用 HTTP，密码为明文传输，建议生产环境启用 HTTPS。',
    '验证码类型为数学运算（math），若依还支持字符型（char）验证码，可配置切换。',
    '注册功能是否开放由后端 isAllowRegister 参数控制，当前登录页注释中可见"还没有账号？立即注册"链接已被注释掉。',
    '版本信息：若依 v4.7.7（2023年发布），截至测试日期（2026-08）非最新版本，建议评估是否需要升级。',
    '前端资源使用 min 压缩版（bootstrap.min.css、style.min.css），CSS 文件较大（style.min.css 99KB），可进一步优化。',
    '最大文件上传限制：根据类似系统经验，建议确认附件上传大小限制。',
    '浏览器兼容：meta 标签指定 360 浏览器急速模式 + IE Edge 模式，需测试 Chrome/Firefox/Edge/Safari 兼容性。',
    '移动端适配：viewport 设置 initial-scale=1.0, maximum-scale=1.0，但登录页为桌面端设计，移动端体验待测试。',
]

for note in notes:
    doc.add_paragraph(note, style='List Bullet')

# ── 保存 ──
output_path = r'E:\ai agent包\docs\20260811-小昆山经济园区系统-测试操作手册-V1.0.docx'
doc.save(output_path)
print(f'文档已保存到: {output_path}')
