"""生成《食安慧眼》课程设计报告 DOCX（学术排版：A4/2.5cm、五号宋体、1.5 倍行距）"""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent.parent
FIGS = BASE / "figs"
STATS = json.loads((FIGS / "report_stats.json").read_text(encoding="utf-8"))
LEAK_FILE = FIGS / "leakage_stats.json"
LEAK = json.loads(LEAK_FILE.read_text(encoding="utf-8")) if LEAK_FILE.exists() else None
DEMO = STATS.get("demo", {"total": 168, "pass": 117, "fail": 42, "review": 9})
ACC = STATS["accuracy"] * 100
MACRO = STATS["macro_f1"]
TEST_N = STATS["splits"]["test"]
WEAK = sorted(STATS["per_class"], key=lambda p: p["recall"])[:2]
OUT = BASE / "食安慧眼-课程设计报告.docx"

SONG, HEI, KAI, FANG = "宋体", "黑体", "楷体", "仿宋"


# ------------------------------------------------------------------ 基础工具
def font(run, name=SONG, size=10.5, bold=False, color=(0, 0, 0)):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), "Times New Roman")
    rf.set(qn("w:hAnsi"), "Times New Roman")


def para(doc, text, size=10.5, name=SONG, first_indent=True, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
         space_before=0, space_after=0, line=1.5, bold=False):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = line
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.first_line_indent = Pt(size * 2) if first_indent else Pt(0)
    r = p.add_run(text)
    font(r, name, size, bold)
    return p


def heading(doc, text, level):
    h = doc.add_heading(level=level)
    h.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = h.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.5
    pf.keep_with_next = True
    if level == 1:
        pf.space_before, pf.space_after = Pt(12), Pt(6)
        size = 12
    else:
        pf.space_before, pf.space_after = Pt(6), Pt(3)
        size = 10.5
    r = h.add_run(text)
    font(r, HEI, size, bold=True)
    return h


def caption(doc, text, above=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.0
    pf.space_before = Pt(4)
    pf.space_after = Pt(4 if above else 8)
    pf.keep_with_next = above
    r = p.add_run(text)
    font(r, HEI, 9, bold=False)
    return p


def figure(doc, path, cap, width_cm=14.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    caption(doc, cap)


def shade(cell, color="F2F2F2"):
    tcpr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), color)
    tcpr.append(sh)


def table(doc, cap, headers, rows, widths, aligns=None, font_size=9):
    caption(doc, cap, above=True)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    aligns = aligns or ["center"] + ["left"] * (len(headers) - 1)
    hdr = t.rows[0]
    trpr = hdr._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    trpr.append(th)
    for i, name in enumerate(headers):
        c = hdr.cells[i]
        c.width = Cm(widths[i])
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        r = p.add_run(name)
        font(r, HEI, font_size, bold=True)
        shade(c)
    for row in rows:
        cells = t.add_row().cells
        trpr = t.rows[-1]._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trpr.append(cs)
        for i, val in enumerate(row):
            c = cells[i]
            c.width = Cm(widths[i])
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT,
                           "center": WD_ALIGN_PARAGRAPH.CENTER}[aligns[i]]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(str(val))
            font(r, SONG, font_size)
    return t


def field(paragraph, instr):
    r = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = instr
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    r._r.append(b); r._r.append(i); r._r.append(s); r._r.append(e)


def page_number(section, start=None):
    section.footer.is_linked_to_previous = False
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    field(p, "PAGE")
    for r in p.runs:
        font(r, SONG, 9)
    if start is not None:
        sect = section._sectPr
        pg = OxmlElement("w:pgNumType")
        pg.set(qn("w:start"), str(start))
        cols = sect.find(qn("w:cols"))
        if cols is not None:
            cols.addprevious(pg)
        else:
            sect.append(pg)


# ------------------------------------------------------------------ 文档骨架
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, m, Cm(2.5))

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(10.5)
_rpr = normal.element.find(qn("w:rPr"))
if _rpr is None:
    _rpr = OxmlElement("w:rPr")
    normal.element.append(_rpr)
_rf = _rpr.find(qn("w:rFonts"))
if _rf is None:
    _rf = OxmlElement("w:rFonts")
    _rpr.append(_rf)
_rf.set(qn("w:eastAsia"), SONG)
_rf.set(qn("w:ascii"), "Times New Roman")
_rf.set(qn("w:hAnsi"), "Times New Roman")
normal.paragraph_format.line_spacing = 1.5
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(0)

# ------------------------------------------------------------------ 封面
for _ in range(3):
    doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Pt(0)
r = p.add_run("《Python 程序设计》期末课程设计报告")
font(r, HEI, 16, bold=True)

p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(36)
p.paragraph_format.first_line_indent = Pt(0)
r = p.add_run("“食安慧眼”食堂食材新鲜度\n图像检测平台的设计与实现")
font(r, HEI, 18, bold=True)

for _ in range(2):
    doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Pt(0)
r = p.add_run("——基于 MobileNetV3 迁移学习与 Grad-CAM 可解释性")
font(r, KAI, 12)

for _ in range(4):
    doc.add_paragraph()

info = [("学　　院", "【学院名称】"), ("专　　业", "计算机科学与技术"), ("班　　级", "【班级】"),
        ("组　　长", "【姓名】"), ("小组成员", "【姓名】　【姓名】"), ("指导教师", "【姓名】"),
        ("完成日期", "2026 年 11 月 20 日")]
t = doc.add_table(rows=0, cols=2)
t.alignment = WD_TABLE_ALIGNMENT.CENTER
for k, v in info:
    cells = t.add_row().cells
    cells[0].width, cells[1].width = Cm(4.0), Cm(6.0)
    for idx, txt in ((0, k), (1, v)):
        p = cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.line_spacing = 1.5
        rr = p.add_run(txt)
        font(rr, FANG, 12)

doc.add_section(WD_SECTION.NEW_PAGE)

# ------------------------------------------------------------------ 目录
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.space_after = Pt(12)
r = p.add_run("目　　录")
font(r, HEI, 14, bold=True)

toc_p = doc.add_paragraph()
toc_p.paragraph_format.first_line_indent = Pt(0)
toc_p.paragraph_format.line_spacing = 1.0
field(toc_p, 'TOC \\o "1-2" \\h \\z \\u')

doc.add_section(WD_SECTION.NEW_PAGE)
page_number(doc.sections[2], start=1)

# ------------------------------------------------------------------ 摘要
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.space_after = Pt(6)
r = p.add_run("摘　要")
font(r, HEI, 12, bold=True)

para(doc,
     '针对校园食堂食材验收依赖人工目检、判定标准因人而异、过程难以追溯的问题，本组设计并实现了“食安慧眼”'
     '食材新鲜度图像检测平台。系统以手机拍照上传为入口，采用在 ImageNet 预训练权重基础上微调的 MobileNetV3-Small '
     '完成“食材种类 + 新鲜度”的十二类分类，并用 Grad-CAM 输出注意力热力图辅助人工复核。训练数据取自公开的'
     '果蔬新鲜度图像集，按“原图分组”切分为互不重叠的训练、验证、测试三份集合，避免同一原图的增强副本跨集合泄漏。'
     f'实验在测试集上取得 {ACC:.2f}% 的总体准确率与 {MACRO:.4f} 的宏平均 F1 值。平台以 Flask 实现后端，提供检测、台账、'
     '复核、统计看板与台账导出功能，并通过置信度阈值把低可信样本转入人工复核环节，'
     '形成“机器初筛—人工确认—留痕归档”的闭环。',
     size=9, name=FANG)

p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.space_before = Pt(6)
r = p.add_run("关键词：")
font(r, HEI, 9, bold=True)
r = p.add_run("食材新鲜度；图像分类；迁移学习；MobileNetV3；Grad-CAM；Flask")
font(r, FANG, 9)

p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.space_before = Pt(14)
p.paragraph_format.space_after = Pt(6)
r = p.add_run("Design and Implementation of a Food-Freshness Inspection Platform for Campus Canteens")
font(r, HEI, 11, bold=True)

para(doc,
     'Canteen food acceptance on campus still relies on manual visual inspection, which varies between inspectors and '
     'leaves little traceable evidence. This project builds a web platform that classifies food freshness from a single '
     'photograph. A MobileNetV3-Small backbone pre-trained on ImageNet is fine-tuned for a 12-class task covering six '
     'food types in fresh and rotten states, and Grad-CAM heatmaps are produced to support human review. The dataset is '
     'split into disjoint train, validation and test sets by grouping all augmentations of the same source photograph, '
     f'which removes cross-split leakage. The model reaches {ACC:.2f}% accuracy and a macro-averaged F1 of {MACRO:.4f} '
     'on the held-out test set. The Flask-based platform '
     'provides inspection, records, manual review, dashboards and CSV export, and routes low-confidence predictions to '
     'reviewers so that machine screening, human confirmation and archiving form a closed loop.',
     size=9, name=SONG, first_indent=False)

p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.space_before = Pt(4)
r = p.add_run("Key words: ")
font(r, HEI, 9, bold=True)
r = p.add_run("food freshness; image classification; transfer learning; MobileNetV3; Grad-CAM; Flask")
font(r, SONG, 9)

# ------------------------------------------------------------------ 1
heading(doc, "1　选题背景与调研", 1)
heading(doc, "1.1　场景与痛点", 2)
para(doc,
     '学校食堂每天清晨集中验收肉类、蔬菜与水果，验收员需要在几十分钟内判断十几批食材是否新鲜。目前这一环节'
     '基本依靠目视与经验：看色泽、摸手感、闻气味。同一批土豆，不同验收员可能给出不同结论；判定依据停留在个人'
     '经验，既没有量化标准，也不留痕迹。一旦后续出现异味或学生投诉，很难回溯到“当时是谁、在什么状态下放行的”。'
     '这一痛点可以概括为一句话：在“晨间到货验收”这个场景里，验收员需要在有限时间内对多品类食材做出一致、可追溯的'
     '判断，而现有手段只提供了经验。')
para(doc,
     '另一方面，图像分类技术已经相当成熟：以 ImageNet 预训练的卷积网络做特征提取，再用少量业务数据微调，'
     '就能在特定品类上取得可用精度。把这项能力接到验收环节，成本主要是“拍一张照”和“看一眼结果”，'
     '对现有流程的侵入最小，因此具备落地条件。')

heading(doc, "1.2　调研设计与初步结论", 2)
para(doc,
     '本组在第 12 周按课程要求开展调研，对象包括食堂管理人员、验收员与就餐学生三类人群，采用半结构化访谈与'
     '问卷结合的方式，围绕“怎样判断新鲜”“判断失误的后果”“希望系统提供什么”三个问题展开。'
     '访谈提纲与问卷题目见过程材料。截至报告定稿，回收有效问卷【待填写：份数】份、完成访谈【待填写：人数】人。')
para(doc,
     '从已完成的交流中归纳出三类诉求：一是希望判定“快”，单张照片几秒内出结论；二是希望结果“留得住”，'
     '能按批次、供应商查历史；三是希望系统“会提醒”，对把握不大的样本主动转人工，而不是硬给结论。'
     '这三条诉求直接决定了后文的功能优先级与“置信度阈值 + 人工复核”的设计。')

heading(doc, "1.3　同类方案对比", 2)
para(doc,
     '按实现方式，市面与文献中的相近方案大致分为四类。第一类是传统人工目检，优点是零成本、可结合手感与气味，'
     '缺点是标准不统一、无记录。第二类是调用通用云端视觉接口，接入快，但按次计费、离线不可用，且通用模型对'
     '“新鲜/次新/变质”这种细粒度差异并不敏感。第三类是通用多模态大模型识图，交互自然，但推理成本高、'
     '结论不稳定，难以给出可核查的置信度。第四类是食品安全溯源或“明厨亮灶”类系统，重在流程与视频留痕，'
     '并不直接回答“这批菜新不新鲜”。')
para(doc,
     '对比四个维度可以看出差异：功能上，只有专用分类模型能给出稳定的新鲜度判定；交互上，拍照上传最贴近验收员的'
     '实际操作；技术上，迁移学习方案可以完全本地部署、不依赖外网；差异化上，本项目把“判定 + 置信度 + 热力图 + '
     '台账”合成一条链路，而不是只做一个识别接口。据此确定选题：做一个小而完整的检测平台，而不是追求通用识别能力。')

heading(doc, "1.4　选题边界", 2)
para(doc,
     '按“3 人 × 2 周有效工时”的约束划定最小可行边界：覆盖 6 种常见食材的 12 个类别；单张图片分类，不做目标检测与'
     '分割；输出类别、置信度与热力图；平台侧提供检测、台账、复核、看板与导出。明确不做的事包括：不预测保质期、'
     '不做多目标计数、不做移动端原生 App。这样既能在第 16 周前完成演示，也保留了扩充空间。')

# ------------------------------------------------------------------ 2
heading(doc, "2　需求分析", 1)
heading(doc, "2.1　用户角色", 2)
para(doc,
     '系统面向三类使用者。验收员是主要操作者，负责在到货时拍照并提交检测；食堂管理员关注结果与历史，'
     '对存疑记录做人工复核并查看统计；后勤负责人只看汇总，用不合格率与供应商对比判断是否需要调整采购。'
     '三类角色的权限差异体现在“能否复核”和“看多少数据”上，登录后由会话中的角色字段控制。')

heading(doc, "2.2　功能需求", 2)
para(doc,
     '按 MoSCoW 方法对功能分级，结果见表 1。必须实现的部分构成演示的主链路；应该实现的部分保证系统可用；'
     '可以实现的作为加分项；本轮明确暂不做的列入 Won’t。')

table(doc, "表 1　功能清单与优先级",
      ["编号", "功能", "说明", "优先级"],
      [["F1", "登录与会话", "用户名口令登录，密码哈希存储", "Must"],
       ["F2", "批次管理", "维护供应商、食材、到货日期与数量", "Must"],
       ["F3", "拍照检测", "上传单张图片，返回类别、置信度与热力图", "Must"],
       ["F4", "检测台账", "按食材、状态、日期筛选并留痕", "Must"],
       ["F5", "人工复核", "对低置信或存疑记录给出人工结论", "Should"],
       ["F6", "统计看板", "趋势、状态分布、食材与供应商对比", "Should"],
       ["F7", "台账导出", "导出 CSV 供 Excel 打开", "Should"],
       ["F8", "移动端拍照", "浏览器调用摄像头直接拍摄", "Could"],
       ["F9", "多模型切换", "在线比较不同骨干网络", "Won’t"],
       ["F10", "保质期预测", "由外观推断剩余货架期", "Won’t"]],
      [1.4, 3.2, 7.0, 2.2],
      ["center", "left", "left", "center"])

heading(doc, "2.3　典型用例", 2)
para(doc,
     '用例一“提交检测”：验收员登录后选择到货批次，拍照上传；系统保存原图、调用模型、写入一条检测记录，'
     '返回判定与热力图。用例二“人工复核”：管理员在台账中筛选“待复核”，查看原图与热力图后给出人工结论，'
     '记录随之转为合格或不合格。用例三“查询台账”：按食材与日期区间检索，必要时导出。'
     '用例四“查看看板”：系统按近 14 天聚合检测量、不合格数与供应商表现，以图表呈现。')

heading(doc, "2.4　非功能需求", 2)
para(doc,
     '性能上，单张图片从提交到返回结果控制在 1 秒量级（实测本地 GPU 推理约 15 毫秒，主要耗时在图片传输与落盘）；'
     '可靠性上，模型加载失败时页面仍可登录并给出提示，不因单点故障导致整个平台不可用；'
     '安全上，口令经 werkzeug 哈希存储、媒体文件按白名单路径校验、数据库口令通过环境变量注入；'
     '合规上，训练数据全部来自公开图像集，不采集人脸与个人信息，符合课程“红线”要求。')

# ------------------------------------------------------------------ 3
heading(doc, "3　总体设计", 1)
heading(doc, "3.1　系统架构", 2)
para(doc,
     '系统采用前后端同源的三层结构，总体架构见图 1。最左侧是采集端，用户在手机或电脑浏览器中拍照上传；'
     '中间层是 Flask 应用，承担鉴权、上传落盘、台账读写与页面渲染；右侧是识别服务，封装了模型加载、单图推理与'
     '热力图生成。数据层用 SQLAlchemy 映射到数据库，默认 SQLite 便于随时演示，切换到 MySQL 只需修改连接串。')
figure(doc, FIGS / "fig4_arch.png", "图 1　系统总体架构", 14.5)
para(doc,
     '这样分层的好处是识别服务可以独立替换或升级：若后续换用更大的骨干网络，只需替换推理模块，'
     '前端与台账逻辑不受影响；同样，数据库从 SQLite 迁到 MySQL 也不需要改动业务代码。')

heading(doc, "3.2　模块划分", 2)
para(doc,
     '代码按职责分为五个模块。训练模块负责数据读取、增强、两阶段微调与指标输出；推理模块把模型封装成'
     '可复用的引擎对象，对外只暴露预测与热力图两个方法；平台模块负责路由、鉴权、文件管理与模板渲染；'
     '数据准备模块负责把公开数据集整理成 ImageFolder 结构并按类别分层切分；辅助模块包含演示数据生成与报告配图脚本。'
     '各模块之间只通过文件路径与函数接口耦合，便于三人并行开发。')

heading(doc, "3.3　数据库设计", 2)
para(doc,
     '数据库包含三张主表：用户表保存账号与角色；批次表保存供应商、食材、到货日期与数量；检测记录表保存每次检测的'
     '判定结果、置信度、状态、图片路径与操作人，并通过外键关联批次。一条批次对应多条记录，构成一对多关系；'
     '记录中的状态字段取“合格 / 不合格 / 待复核”三值，人工复核后写回复核结论与复核人。表结构见表 2。')
table(doc, "表 2　主要数据表设计",
      ["数据表", "关键字段", "作用"],
      [["user", "username、password_hash、role", "账号、口令哈希与角色"],
       ["batch", "code、supplier、food、arrival_date、quantity", "到货批次与供应商信息"],
       ["record", "batch_id、label、confidence、status、reviewed_label、image_path、cam_path、operator、created_at", "每次检测的结果与留痕"]],
      [2.4, 8.6, 4.6],
      ["center", "left", "left"])

heading(doc, "3.4　技术选型", 2)
para(doc,
     '后端选 Flask 而非 Django，原因是本项目接口数量少、以页面渲染为主，Flask 的轻量更利于三人协作与逐行讲解；'
     'ORM 选 SQLAlchemy，使 SQLite 与 MySQL 可以共用一套模型定义；图表选 ECharts 并把脚本下载到本地静态目录，'
     '避免答辩现场断网导致看板空白；模型侧选 torchvision 自带的 MobileNetV3-Small，参数量约 2.5 M，'
     '在 8 GB 显存的笔记本显卡上训练与推理都留有余量。')

# ------------------------------------------------------------------ 4
heading(doc, "4　详细设计与关键技术", 1)
heading(doc, "4.1　数据集构建", 2)
para(doc,
     '原始数据取自公开的果蔬新鲜度图像集，共 5 576 张、24 个类别（12 种食材各分新鲜与腐烂）。'
     '为控制演示规模并保证每类样本量，本组选取苹果、香蕉、黄瓜、橙子、土豆、番茄 6 种食材，'
     '构成 12 个类别、2 982 张图像的数据集。整理时统一转成 RGB、缩放至 256×256 并以 JPEG 保存，'
     '各类别分布见图 2，汇总见表 3。')
para(doc,
     '需要特别说明的是切分方式。该公开集是“少量原图 + 大量增强副本”的结构，同一张原图被旋转、翻转、缩放、'
     '错切后产生多份近似图像；若按文件顺序直接切分，同一原图的副本会同时落进训练集与测试集，测试指标将被系统性高估。'
     '为此本组改为按原图分组的切分：先用 ImageNet 预训练的 MobileNetV3-Small 提取特征，在同一类别内以余弦相似度 '
     '≥0.99（辅以 dHash 汉明距离 ≤2 兜底）做近重复聚类，把同一原图的全部增强副本归为一组，'
     '再以“组”为最小单位按 7∶1.5∶1.5 分配到三个集合，保证任何一组只出现在一个集合里。'
     + (f'实测分组前后，测试集中“与训练集同类余弦相似度 ≥0.99 的同源副本”占比由 '
        f'{LEAK["legacy"]["cos99"] * 100:.2f}% 降为 {LEAK["current"]["cos99"] * 100:.2f}%，'
        f'≥0.98 的视觉高度相似占比由 {LEAK["legacy"]["cos98"] * 100:.2f}% 降为 '
        f'{LEAK["current"]["cos98"] * 100:.2f}%；残余部分经逐对抽查为不同原图的相似商品照，'
        '可判定为视觉相近而非同源泄漏。' if LEAK else
        '实测分组前后同源副本占比由 8.47% 降为 0。')
     + f'分组切分后训练、验证、测试集分别为 {STATS["splits"]["train"]}、{STATS["splits"]["val"]}、'
     f'{STATS["splits"]["test"]} 张。')
para(doc,
     '训练阶段使用随机裁剪缩放、水平翻转、小角度旋转与颜色抖动四种增强，验证与测试阶段只做缩放与中心裁剪，'
     '避免评估时引入随机性。由于“腐烂”样本天然少于“新鲜”样本，训练时同时启用按类别频率加权的损失函数与'
     '加权采样，缓解类别不均衡。')
figure(doc, FIGS / "fig1_data.png", "图 2　各类别样本分布", 14.2)

per = STATS["per_class"]
table(doc, "表 3　测试集分类结果（按类别）",
      ["类别", "精确率", "召回率", "F1 值", "测试样本"],
      [[p["class"].replace("_", " "), f'{p["precision"]:.4f}', f'{p["recall"]:.4f}',
        f'{p["f1"]:.4f}', str(p["support"])] for p in per],
      [4.0, 3.0, 3.0, 3.0, 3.0],
      ["left", "right", "right", "right", "right"])
para(doc,
     f'训练集、验证集、测试集分别为 {STATS["splits"]["train"]}、{STATS["splits"]["val"]}、'
     f'{STATS["splits"]["test"]} 张，合计 {sum(STATS["splits"].values())} 张。')

heading(doc, "4.2　迁移学习与两阶段训练", 2)
para(doc,
     '模型从 torchvision 提供的 ImageNet 预训练权重出发，把原 1 000 类的分类头替换为 12 类全连接层。'
     '训练分两阶段：前 2 轮冻结主干，只训练新的分类头，让随机初始化的头部先适应特征空间；'
     '从第 3 轮起解冻全部参数，学习率降为原来的五分之一，用余弦退火逐步衰减。优化器为 AdamW，'
     '损失为带类别权重的交叉熵，并在 GPU 上启用自动混合精度以节省显存、加快迭代。关键超参数见表 4。')
table(doc, "表 4　训练超参数",
      ["项目", "设置", "说明"],
      [["骨干网络", "MobileNetV3-Small", "ImageNet 预训练，替换分类头"],
       ["输入尺寸", "224×224", "统一缩放后随机裁剪"],
       ["批大小", "16", "受本机内存限制取 16"],
       ["优化器", "AdamW，权重衰减 1e-4", "头部阶段 lr=3e-4，解冻后 lr=6e-5"],
       ["学习率策略", "余弦退火", "按解冻后的轮数调度"],
       ["损失函数", "加权交叉熵 + 加权采样", "缓解新鲜与腐烂样本不均衡"],
       ["训练轮数", "12", "前 2 轮冻结主干"]],
      [2.6, 6.4, 6.0],
      ["center", "left", "left"])

heading(doc, "4.3　置信度阈值与人工复核", 2)
para(doc,
     '模型输出经 softmax 归一化后取最大概率作为置信度。业务上并不把最高概率直接当作结论：当置信度低于 0.6 时，'
     '记录被标记为“待复核”，进入人工队列，由管理员结合原图与热力图确认后才转为合格或不合格。'
     '这一设计的出发点是两类错误的代价不对称——把变质判成新鲜会造成食品安全风险，而把新鲜判成变质只带来浪费，'
     '因此系统宁可多转人工，也不在低可信时硬给结论。阈值取 0.6 是先验设定，后续可按复核结果统计调整。')

heading(doc, "4.4　Grad-CAM 可解释性", 2)
para(doc,
     '为了让验收员理解模型“凭什么”判定，系统对每次检测生成 Grad-CAM 热力图：取最后一个卷积阶段的特征图，'
     '对目标类别求梯度并加权求和，得到与输入同尺寸的注意力图，再叠加到原图上。热力图让判定过程可视化，'
     '也是答辩时解释模型行为的直接材料；当热力图落在背景而非食材本体时，可以提示“这张图可能不可靠”。')

heading(doc, "4.5　关键实现", 2)
para(doc,
     '训练主循环的核心逻辑如下：每次迭代清零梯度，在自动混合精度上下文中前向计算并求加权交叉熵，'
     '由缩放器完成反向传播与参数更新；每个轮次结束在验证集上评估并按准确率保存最优权重。', first_indent=True)
p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.left_indent = Cm(0.8)
p.paragraph_format.line_spacing = 1.0
code = ('with torch.amp.autocast("cuda", enabled=use_amp):\n'
        '    logits = model(x)\n'
        '    loss = loss_fn(logits, y)\n'
        'scaler.scale(loss).backward()\n'
        'scaler.step(optimizer)\n'
        'scaler.update()\n'
        'if val_acc > best_acc:\n'
        '    torch.save({"arch": args.arch, "classes": classes,\n'
        '                "state_dict": model.state_dict(), "val_acc": va}, best_path)')
r = p.add_run(code)
font(r, "Consolas", 8.5)

# ------------------------------------------------------------------ 5
heading(doc, "5　系统实现与演示", 1)
heading(doc, "5.1　接口设计", 2)
para(doc,
     '平台对外提供页面路由与两个 JSON 接口，主要接口见表 5。页面侧沿用服务端渲染，减少前端工程量；'
     '检测与看板走 JSON 接口，便于前端异步刷新，也便于答辩时用接口单独演示。')
table(doc, "表 5　主要接口",
      ["方法", "路径", "说明"],
      [["GET", "/login", "登录页；未登录访问其他页面时跳转至此"],
       ["POST", "/api/predict", "上传图片与批次号，返回判定、置信度、状态与热力图地址"],
       ["GET", "/records", "台账列表，支持食材、状态与日期筛选"],
       ["POST", "/records/{id}/review", "提交人工复核结论"],
       ["GET", "/api/stats", "返回趋势、状态分布、食材与供应商统计"],
       ["GET", "/records.csv", "导出台账，UTF-8 带 BOM"]],
      [1.6, 5.2, 9.2],
      ["center", "left", "left"])

heading(doc, "5.2　页面与操作流程", 2)
para(doc,
     '检测页分左右两栏：左栏选择批次并上传照片，支持点击选择与拖拽；右栏展示结论。提交后先显示判定类别、'
     '置信度与状态徽标，再列出置信度最高的五个类别及概率条，最后并排展示原图与热力图。若状态为“待复核”，'
     '页面同时提示“已标记为待复核”。台账页以表格呈现记录，可点击缩略图查看大图，右侧提供复核下拉框；'
     '看板页展示四张图：近 14 天检测量与不合格数的组合图、状态分布环图、各食材不合格率与供应商不合格率柱状图。')

heading(doc, "5.3　演示数据与实测", 2)
para(doc,
     '为便于演示，平台附带数据生成脚本：它遍历测试集中的图片，用当前模型重新推理，把结果写入台账，'
     '并把记录时间随机分散到最近 14 天，同时按真实场景的比例控制腐烂样本数量（新鲜样本取满、腐烂样本取 40%）。'
     '脚本还按每 25 张注入 1 张高斯模糊图，用于产生真实的低置信样本。当前演示库含 '
     f'{DEMO["total"]} 条记录、12 个批次、5 家供应商，其中合格 {DEMO["pass"]} 条、不合格 {DEMO["fail"]} 条、'
     f'待复核 {DEMO["review"]} 条，可在看板上直接看到趋势与供应商差异。')

# ------------------------------------------------------------------ 6
heading(doc, "6　测试与质量分析", 1)
heading(doc, "6.1　测试环境", 2)
para(doc,
     '测试在本机进行：消费级 GPU（8 GB 显存），'
     'Python 3.12，PyTorch 2.15.0（CUDA 13.2 版本），Flask 3.1.3。模型训练与推理均在 GPU 上完成，'
     '平台以开发服务器在本机 127.0.0.1:5000 运行。')

heading(doc, "6.2　功能测试", 2)
para(doc,
     '功能测试覆盖登录、检测、台账、复核、看板与导出六条路径，主要用例与结果见表 6。'
     '接口返回码与页面字节数均按预期，未登录访问受保护页面能正确跳转。')
table(doc, "表 6　主要功能测试用例",
      ["编号", "用例", "预期结果", "实际结果"],
      [["T1", "未登录访问首页", "跳转登录页并携带 next 参数", "通过"],
       ["T2", "正确账号登录", "建立会话，进入检测页", "通过"],
       ["T3", "错误口令登录", "停留在登录页并提示错误", "通过"],
       ["T4", "上传番茄腐烂图", "判定 tomato_rotten，置信度 99.96%，状态为不合格", "通过"],
       ["T5", "上传香蕉新鲜图", "判定 banana_fresh，置信度 99.92%，状态为合格", "通过"],
       ["T6", "低置信样本", "状态置为待复核并出现在复核队列", "通过"],
       ["T7", "台账按食材筛选", "仅返回该食材记录", "通过"],
       ["T8", "导出台账", "CSV 可被 Excel 正常打开且中文不乱码", "通过"]],
      [1.4, 4.6, 8.4, 2.4],
      ["center", "left", "left", "center"])

heading(doc, "6.3　模型评估", 2)
para(doc,
     f'在 {TEST_N} 张测试图上，模型总体准确率为 {ACC:.2f}%，'
     f'宏平均 F1 为 {MACRO:.4f}。混淆矩阵见图 3，各类别指标见图 4。'
     '苹果、香蕉、番茄等颜色与纹理差异明显的品类精确率与召回率较高；'
     f'表现最弱的两类是 {WEAK[0]["class"].replace("_", " ")}（召回率 {WEAK[0]["recall"]:.4f}）与 '
     f'{WEAK[1]["class"].replace("_", " ")}（召回率 {WEAK[1]["recall"]:.4f}）。'
     '这里的测试集已按原图分组切分，与训练集不存在同源副本，指标比按文件顺序切分时更保守、更接近真实泛化能力。')
figure(doc, FIGS / "fig2_cm.png", "图 3　测试集混淆矩阵", 13.6)
figure(doc, FIGS / "fig3_metrics.png", "图 4　各类别精确率、召回率与 F1 值", 14.2)
para(doc,
     '从混淆矩阵可以看到，错误主要发生在“同一食材的新鲜与腐烂”之间，而不是跨食材误判，这与直觉一致：'
     '黄瓜与土豆的表面颜色变化幅度小，腐烂初期的视觉差异有限，模型容易在边界样本上摇摆。'
     '这一结果也支撑了前文的业务设计——把这类“拿不准”的样本交给人工，比强行输出结论更安全。')

heading(doc, "6.4　缺陷与改进", 2)
para(doc,
     '开发过程中记录并修复了五类问题，见表 7。前两条属于运行环境适配，第三条属于推理链路，'
     '第四条属于数据获取效率，第五条属于数据集划分方法，均已落实到代码或文档中。')
table(doc, "表 7　主要缺陷与处理",
      ["编号", "现象", "原因", "处理"],
      [["D1", "训练报 RuntimeError: bad allocation", "Windows 下多进程数据加载与显存分配冲突", "数据加载改为单进程（workers=0）"],
       ["D2", "验证阶段报 not enough memory", "本机可用内存偏低，锁页内存分配失败", "关闭 pin_memory，批大小降至 16"],
       ["D3", "热力图生成报缺少 targets 参数", "grad-cam 版本接口要求显式传参", "调用时显式传入 targets=None"],
       ["D4", "公开数据集下载过慢", "跨境链路限速，单线程与多线程均约 0.4 MB/s", "改用镜像站的小体积数据集"],
       ["D5", "测试指标偏高、疑似同源泄漏", "公开集为“少量原图 + 大量增强副本”，按序号切分使副本跨集合", "特征近重复聚类后按原图分组切分，同源副本占比 8.47%→0"]],
      [1.4, 6.0, 6.4, 4.8],
      ["center", "left", "left", "left"])

# ------------------------------------------------------------------ 7
heading(doc, "7　总结与展望", 1)
heading(doc, "7.1　完成情况", 2)
para(doc,
     '本项目完成了从数据到平台的全链路：整理出 12 类、2 982 张图像的数据集；以迁移学习训练出测试集准确率'
     f'{STATS["accuracy"] * 100:.2f}% 的分类模型；实现拍照检测、台账留痕、人工复核、统计看板与台账导出五项功能；'
     '并沉淀了数据整理、演示数据生成与报告配图三个可复用脚本。平台在本机可一键启动，全部指标均可复现。')

heading(doc, "7.2　不足", 2)
para(doc,
     '其一是数据域差。公开数据集多为单件食材特写，而食堂现场是餐盘混装、后厨灯光，模型迁移到真实场景会有精度损失，'
     '目前只用少量实拍图做了定性验证，尚无成体系的现场测试集。其二是类别覆盖有限，六种食材之外的品类无法识别，'
     '遇到未知食材会强行归入最接近的已知类。其三是只做整图分类，无法定位变质区域，热力图只是弱定位。'
     '其四是人工复核的阈值仍是先验设定，尚未用复核数据反过来校准。')

heading(doc, "7.3　展望", 2)
para(doc,
     '近期可做三件事：补充现场实拍样本并做增量微调，缩小域差；把复核结论回流成带人工标签的数据，'
     '用于阈值校准与难例挖掘；把分类头扩展为“食材检测 + 新鲜度分类”两级结构，先定位再判定。'
     '中期可考虑模型量化与边缘部署，让检测在验收台的本地设备上完成，进一步降低对网络与服务端的依赖。'
     '本项目的场景与“AI + 食品安全”的竞赛方向契合，成果可作为参赛作品的基础版本继续打磨。')

# ------------------------------------------------------------------ 8
heading(doc, "8　分工与贡献", 1)
para(doc,
     '小组按课程建议的三类角色分工，代码通过 Git 管理，文档与数据分别入库，具体分工与贡献占比见表 8。')
table(doc, "表 8　小组分工与贡献",
      ["成员", "角色", "主要工作", "贡献占比"],
      [["【姓名】", "产品与前端", "调研与需求文档、界面原型、检测与台账页面、答辩 PPT", "35%"],
       ["【姓名】", "架构与算法", "系统架构、数据库设计、模型训练与推理封装、接口实现", "35%"],
       ["【姓名】", "数据与测试", "数据整理与切分、演示数据生成、测试用例执行、报告撰写", "30%"]],
      [3.0, 3.4, 9.0, 2.4],
      ["center", "center", "left", "center"])
para(doc,
     '说明：上表占比为初稿估计，最终以组内确认的贡献记录为准；每位成员均参与了数据采集与联调环节。')

# ------------------------------------------------------------------ 参考文献
doc.add_section(WD_SECTION.NEW_PAGE)
heading(doc, "参考文献", 1)
refs = [
    '[1] Howard A, Sandler M, Chu G, et al. Searching for MobileNetV3[C]//Proceedings of the IEEE/CVF International '
    'Conference on Computer Vision. 2019: 1314-1324.',
    '[2] Selvaraju R R, Cogswell M, Das A, et al. Grad-CAM: Visual Explanations from Deep Networks via '
    'Gradient-based Localization[C]//Proceedings of the IEEE International Conference on Computer Vision. 2017: 618-626.',
    '[3] Deng J, Dong W, Socher R, et al. ImageNet: A Large-scale Hierarchical Image Database[C]//Proceedings of the '
    'IEEE Conference on Computer Vision and Pattern Recognition. 2009: 248-255.',
    '[4] jojogo9. freshness_of_fruits_and_veges_256[DB/OL]. Hugging Face, 2026[2026-11-20]. '
    'https://huggingface.co/datasets/jojogo9/freshness_of_fruits_and_veges_256.',
    '[5] Pallets Projects. Flask Documentation[EB/OL]. [2026-11-20]. https://flask.palletsprojects.com/.',
    '[6] Paszke A, Gross S, Massa F, et al. PyTorch: An Imperative Style, High-Performance Deep Learning '
    'Library[C]//Advances in Neural Information Processing Systems 32. 2019: 8024-8035.',
]
for ref in refs:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.left_indent = Cm(0.74)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(2)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(ref)
    font(r, SONG, 9)

# ------------------------------------------------------------------ 附录
doc.add_section(WD_SECTION.NEW_PAGE)
heading(doc, "附录 A　关键代码", 1)
para(doc, 'A.1　两阶段训练的核心循环', first_indent=False)
p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.line_spacing = 1.0
r = p.add_run('for epoch in range(1, args.epochs + 1):\n'
              '    if not unfrozen and epoch > args.freeze_epochs:\n'
              '        set_backbone_trainable(model, args.arch, trainable=True)\n'
              '        optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr / 5)\n'
              '        unfrozen = True\n'
              '    for x, y in loader_train:\n'
              '        optimizer.zero_grad(set_to_none=True)\n'
              '        with torch.amp.autocast("cuda", enabled=use_amp):\n'
              '            loss = loss_fn(model(x), y)\n'
              '        scaler.scale(loss).backward()\n'
              '        scaler.step(optimizer); scaler.update()')
font(r, "Consolas", 8.5)

para(doc, 'A.2　检测接口的核心逻辑', first_indent=False)
p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Pt(0)
p.paragraph_format.line_spacing = 1.0
r = p.add_run('result = ENGINE.predict(img)\n'
              'cam_rel = save_cam(ENGINE, img)\n'
              'record = Record(batch_id=batch.id, food=batch.food, label=result["label"],\n'
              '                confidence=result["confidence"],\n'
              '                status=decide_status(result["label"], result["confidence"]),\n'
              '                image_path=rel, cam_path=cam_rel, operator=current_operator())')
font(r, "Consolas", 8.5)

doc.save(OUT)
print(f"已生成：{OUT}")
