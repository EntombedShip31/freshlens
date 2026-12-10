# -*- coding: utf-8 -*-
"""生成《食安慧眼——从零制作全流程》Word 文档"""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = Path(r'.\docs\食安慧眼-从零制作全流程文档.docx')

HEI = '黑体'
SONG = '宋体'
KAI = '楷体'
MONO = 'Consolas'


def set_run_font(run, cn=SONG, size=12, bold=False, color=(0, 0, 0)):
    run.font.name = 'Times New Roman'
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.append(rFonts)
    rFonts.set(qn('w:ascii'), 'Times New Roman')
    rFonts.set(qn('w:hAnsi'), 'Times New Roman')
    rFonts.set(qn('w:eastAsia'), cn)


def para(doc, text, cn=SONG, size=12, bold=False, align='justify', indent=True,
         before=0, after=0, line=1.5, keep_next=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    pf.first_line_indent = Pt(size * 2) if indent else Pt(0)
    pf.left_indent = Pt(0)
    pf.right_indent = Pt(0)
    pf.alignment = {'justify': WD_ALIGN_PARAGRAPH.JUSTIFY, 'center': WD_ALIGN_PARAGRAPH.CENTER,
                    'left': WD_ALIGN_PARAGRAPH.LEFT}[align]
    pf.keep_with_next = keep_next
    r = p.add_run(text)
    set_run_font(r, cn, size, bold)
    return p


def heading(doc, text, level):
    style = f'Heading {level}'
    p = doc.add_paragraph(style=style)
    pf = p.paragraph_format
    sizes = {1: 16, 2: 14, 3: 12}
    befores = {1: 14, 2: 11, 3: 9}
    afters = {1: 6, 2: 5, 3: 4}
    pf.space_before = Pt(befores[level])
    pf.space_after = Pt(afters[level])
    pf.first_line_indent = Pt(0)
    pf.left_indent = Pt(0)
    pf.line_spacing = 1.5
    pf.keep_with_next = True
    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text)
    set_run_font(r, HEI, sizes[level], True)
    return p


def code(doc, lines):
    for ln in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(18)
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.15
        r = p.add_run(ln)
        set_run_font(r, MONO, 10)


def caption(doc, text, before=4, after=6):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.5
    pf.keep_with_next = False
    r = p.add_run(text)
    set_run_font(r, SONG, 10.5)
    return p


def bullet(doc, text, size=12):
    p = doc.add_paragraph(style='List Bullet')
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.left_indent = Cm(0.74)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.5
    r = p.add_run(text)
    set_run_font(r, SONG, size)


def set_cell_borders(cell, sz=4):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement('w:tcBorders')
    for edge in ('top', 'left', 'bottom', 'right'):
        el = OxmlElement(f'w:{edge}')
        el.set(qn('w:val'), 'single')
        el.set(qn('w:sz'), str(sz))
        el.set(qn('w:color'), '000000')
        borders.append(el)
    tcPr.append(borders)


def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), color)
    tcPr.append(shd)


def table(doc, header, rows, widths=None, align=None, cap=None, font_size=10.5):
    if cap:
        caption(doc, cap, before=6, after=4)
    t = doc.add_table(rows=1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    hdr = t.rows[0]
    trPr = hdr._tr.get_or_add_trPr()
    th = OxmlElement('w:tblHeader')
    th.set(qn('w:val'), 'true')
    trPr.append(th)
    cs = OxmlElement('w:cantSplit')
    trPr.append(cs)
    for i, txt in enumerate(header):
        cell = hdr.cells[i]
        cell.text = ''
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(txt)
        set_run_font(r, SONG, font_size, True)
        shade(cell, 'F2F2F2')
        set_cell_borders(cell)
    for row in rows:
        tr = t.add_row()
        trPr = tr._tr.get_or_add_trPr()
        cs = OxmlElement('w:cantSplit')
        trPr.append(cs)
        for i, txt in enumerate(row):
            cell = tr.cells[i]
            cell.text = ''
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            a = 'center' if (i == 0 or (align and align[i] == 'center')) else (
                'right' if (align and align[i] == 'right') else 'left')
            p.alignment = {'center': WD_ALIGN_PARAGRAPH.CENTER, 'right': WD_ALIGN_PARAGRAPH.RIGHT,
                           'left': WD_ALIGN_PARAGRAPH.LEFT}[a]
            r = p.add_run(str(txt))
            set_run_font(r, SONG, font_size)
            set_cell_borders(cell)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    caption(doc, '', before=0, after=0)
    return t


def add_toc(doc):
    p = doc.add_paragraph()
    run = p.add_run()
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(qn('w:fldCharType'), 'separate')
    t = OxmlElement('w:t')
    t.text = '（目录：在 Word 中按 Ctrl+A 后按 F9 更新）'
    fldChar3 = OxmlElement('w:fldChar')
    fldChar3.set(qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instr)
    run._r.append(fldChar2)
    run._r.append(t)
    run._r.append(fldChar3)
    set_run_font(run, SONG, 12)


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = 'PAGE'
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instr)
    run._r.append(fldChar2)
    set_run_font(run, SONG, 10.5)


def build():
    doc = Document()
    # 页面
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    for attr in ('top_margin', 'bottom_margin', 'left_margin', 'right_margin'):
        setattr(sec, attr, Cm(2.5))
    add_page_number(sec)

    # 基础样式
    normal = doc.styles['Normal']
    normal.font.name = 'Times New Roman'
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), SONG)

    # ---------------- 封面
    for _ in range(3):
        para(doc, '', indent=False)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run('食安慧眼：食堂食材新鲜度图像检测助手')
    set_run_font(r, HEI, 22, True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(18)
    r = p.add_run('从零开始制作全流程')
    set_run_font(r, HEI, 18, True)

    para(doc, '本文记录该项目从环境准备、数据获取、模型训练、服务开发、界面设计到服务器上线的完整过程，'
              '每一步都给出可执行的命令、实际产生的数据和踩过的坑，供复现、答辩与后续迭代使用。',
         cn=KAI, size=12, align='center', indent=False, before=12, after=12)

    for _ in range(6):
        para(doc, '', indent=False)
    for line in ['课程名称：Python 程序设计', '设计题目：题目六　食堂食材新鲜度图像检测助手',
                 '专业班级：计算机科学与技术', '姓名：喻冬毅', '完成时间：2026 年 12 月']:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(line)
        set_run_font(r, SONG, 14)

    doc.add_page_break()

    # ---------------- 目录
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run('目　录')
    set_run_font(r, HEI, 16, True)
    add_toc(doc)
    doc.add_page_break()

    # ================= 1 项目概况
    heading(doc, '1　项目概况', 1)
    para(doc, '题目六要求做一个“食堂食材新鲜度图像检测助手”：现场拍照上传，秒级给出类别、置信度和热力图，'
              '结果自动写入台账并带上批次、供应商、经手人，低置信度记录转人工复核，看板按食材与供应商统计不合格率，'
              '支持一键导出 CSV，断网也能完整演示。指定技术栈为 Flask + MySQL，数据集每个类别不少于 200 张，'
              '模型允许使用 MobileNet、ResNet 等预训练网络做迁移学习。')

    heading(doc, '1.1　最终成品', 2)
    para(doc, '成品是一套本地可离线运行、同时部署在公网服务器上的 Web 应用，包含四个页面：')
    bullet(doc, '检测页：选择到货批次、上传照片，返回食材品类、新鲜/腐烂判定、置信度、Top-5 概率和 Grad-CAM 热力图，并写入台账。')
    bullet(doc, '台账页：按食材、状态、日期筛选，逐条查看图片与判定，待复核记录可人工改判，经手人一并入库。')
    bullet(doc, '看板页：近 14 天检测量与不合格数趋势、状态分布环形图、各食材不合格率、各供应商不合格率。')
    bullet(doc, '导出页：一键导出 CSV，用 UTF-8 BOM 编码，Excel 双击打开不乱码。')

    heading(doc, '1.2　技术选型', 2)
    table(doc,
          ['环节', '选型', '理由'],
          [['模型', 'MobileNetV3-Small（ImageNet 预训练）', '640 万参数，笔记本显卡几分钟一轮，服务器 CPU 也能跑'],
           ['训练框架', 'PyTorch 2.x + torchvision', '迁移学习接口成熟，Grad-CAM 生态完善'],
           ['热力图', 'Grad-CAM（最后一层卷积）', '不需要额外模型，能直接说明模型看的是哪里'],
           ['服务', 'Flask + Flask-SQLAlchemy', '轻量、和课程要求一致，单文件即可跑起来'],
           ['数据库', 'MySQL 8.0（本地）/ SQLite（服务器）', '课程要求 MySQL；服务器内存有限，演示库改用文件型数据库'],
           ['前端', 'Jinja2 模板 + 原生 CSS + ECharts', '无需构建工具，断网可用，ECharts 本地打包'],
           ['服务器推理', 'ONNX Runtime（导出 ONNX）', '服务器禁用 torch，ONNX 只占约百兆内存'],
           ],
          widths=[2.6, 6.4, 7.0], cap='表 1　技术选型')

    heading(doc, '1.3　环境清单', 2)
    table(doc,
          ['项目', '实际配置'],
          [['操作系统', 'Windows（开发）／Linux（服务器）'],
           ['Python', '3.12，虚拟环境位于 .venv'],
           ['显卡', '消费级 GPU，8 GB 显存'],
           ['数据库', 'MySQL 8.0，服务名 MySQL80，端口 3306'],
           ['服务器', '47.109.111.100，2 核 1.8 GB 内存，域名 freshlens.therecall.xyz'],
           ],
          widths=[3.2, 12.8], cap='表 2　环境清单')

    # ================= 2 环境
    heading(doc, '2　从零搭建开发环境', 1)
    heading(doc, '2.1　创建虚拟环境', 2)
    para(doc, '不要用系统自带的 Python，也不要装 3.13 以上版本（PyTorch 轮子跟进慢）。虚拟环境放在 E 盘，'
              '避免把几个 G 的依赖塞进系统盘。')
    code(doc, [
        'uv venv .venv --python 3.12',
        '.venv\\Scripts\\Activate.ps1',
        '$env:PIP_CACHE_DIR = ".pip-cache"',
    ])

    heading(doc, '2.2　安装依赖', 2)
    para(doc, 'PyTorch 必须按 CUDA 版本单独装，剩下的一次装上。依赖清单同时写进 requirements.txt，'
              '换机器时一条命令就能还原。')
    code(doc, [
        'uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124',
        'uv pip install flask flask-sqlalchemy pymysql pandas pillow numpy scikit-learn',
        'uv pip install pytorch-grad-cam onnx onnxruntime onnxscript',
    ])
    para(doc, '导出 ONNX 时才需要 onnx 和 onnxscript；只做训练和本地演示可以不装。')

    heading(doc, '2.3　建库与建表', 2)
    para(doc, '本地用 MySQL，先建库再用脚本建表。三张表分别是用户、批次、检测记录，'
              '记录表通过 batch_id 关联批次，这样批次和供应商只在批次表里存一份，避免重复和写错。')
    code(doc, [
        'mysql -u root -p -e "CREATE DATABASE shian CHARACTER SET utf8mb4;"',
        'python scripts\\init_mysql.py',
        'python scripts\\verify_mysql.py',
    ])
    para(doc, '建表脚本执行完，用 verify_mysql.py 打印三张表的字段和行数，确认字符集是 utf8mb4，'
              '否则中文食材名和供应商名会变问号。')

    heading(doc, '2.4　目录结构', 2)
    para(doc, '项目按“代码、模型、数据、产物”分开摆，训练产物、部署包、截图素材各占一个目录，'
              '临时脚本用完就删，避免几个月后自己都分不清哪个是最新版。')
    table(doc,
          ['目录／文件', '作用'],
          [['app.py', 'Flask 入口：路由、接口、页面渲染'],
           ['decision.py', '鲜腐两级判定与阈值'],
           ['inference.py', 'PyTorch 推理引擎（本地）'],
           ['inference_onnx.py', 'ONNX 推理引擎（服务器）'],
           ['train.py', '基础训练脚本'],
           ['train_rand.py', '背景随机化训练脚本'],
           ['models/', 'ONNX 模型、分类头权重、元信息'],
           ['runs/', '训练产物 best.pt 与指标'],
           ['scripts/', '建表、灌数、导出、文档生成等脚本'],
           ['dev/', '与实验无关的辅助脚本：文档/PPT/图表生成、灌演示数据、冒烟测试'],
           ['docs/', '报告、部署说明、本流程文档、答辩材料'],
           ['templates/ static/', 'Jinja2 模板与样式'],
           ['instance/uploads/', '数据库文件与上传图片'],
           ],
          widths=[5.0, 11.0], cap='表 3　主要目录')

    # ================= 3 数据
    heading(doc, '3　数据准备', 1)
    heading(doc, '3.1　数据来源与许可', 2)
    para(doc, '训练数据来自公开数据集，原始出处是 2022 年发布的水果与蔬菜新鲜度实拍集（Mendeley Data，'
              'DOI 10.17632/bdd69gyhv8.1，CC BY 4.0 许可），图像为水果店与果园实拍后统一缩放、增强得到的 256 像素版本。'
              '实际下载的是 HuggingFace 上的镜像仓库 jojogo9/freshness_of_fruits_and_veges_256，'
              '以 parquet 格式保存，文件 94.4 MB，下载落位 datasets\\raw\\fresh_256.parquet。')
    para(doc, '这一点在报告里必须写清楚：图片是真实照片，不是 AI 生成的；许可是 CC BY 4.0，'
              '用于课程设计属于合规使用；镜像仓库只做分发，内容与原始集同源。')

    heading(doc, '3.2　整理成训练格式', 2)
    para(doc, '把 parquet 拆成按类别分文件夹的结构，PyTorch 的 ImageFolder 可以直接读。'
              '类别名统一用“食材_状态”的写法，前端展示时再翻译成中文，这样标签本身就是可解析的。')
    code(doc, [
        'datasets\\shian\\train\\apple_fresh\\*.jpg',
        'datasets\\shian\\train\\apple_rotten\\*.jpg',
        '……　共 12 类：apple / banana / cucumber / orange / potato / tomato × fresh / rotten',
    ])

    heading(doc, '3.3　数据体检：发现测试集被增强副本污染', 2)
    para(doc, '第一版按文件顺序切分，训练 2090 张、验证 446 张、测试 437 张，测出准确率 95.88%，当时就交付了。'
              '后来做数据体检时发现问题：同一个原始图会派生出多张增强版本（旋转、翻转、亮度变化），'
              '如果它们被分到不同集合，测试集就相当于提前看过答案。')
    para(doc, '用 dHash 感知哈希逐张比对，结果显示测试集 437 张里有 289 张（66.1%）与训练集同类别图片近乎重复。'
              '这不是模型强，是考题泄了。于是重写切分脚本，按“原图分组”切：同一张原图的所有增强版本只进一个集合，'
              '三个集合互不交叉。')

    heading(doc, '3.4　重切后的数据口径', 2)
    table(doc,
          ['集合', '张数', '用途'],
          [['train', '2111', '训练，做随机裁剪、翻转、颜色抖动（含 21 张实拍）'],
           ['val', '446', '每轮验证，选最优权重'],
           ['test', '446', '只在最后评估一次，不参与调参'],
           ],
          widths=[3.0, 3.0, 10.0], cap='表 4　最终数据集划分')
    para(doc, '重切后测试准确率 96.19%（口径变了，不能和 95.88% 直接比较），宏平均 F1 为 0.9655。'
              '这个数字才是能写进报告、能在答辩时被追问的数字。')

    heading(doc, '3.5　补 21 张网上实拍图', 2)
    para(doc, '公开集全是白底、单果、摆拍，模型没见过食堂的样子。为此按“腐烂香蕉、发霉番茄、发芽土豆、腐烂黄瓜、'
              '发霉橙子、腐烂苹果、新鲜番茄”等关键词在图库里检索，下载 23 张候选，逐张目检，'
              '剔掉带水印的、同一张图的不同尺寸、以及标着腐烂其实混了新鲜果的 2 张，最后留 21 张。')
    para(doc, '统一处理：长边缩到 720 像素，存成 JPEG 质量 92，文件名加 real_ 前缀，只放进 train 的对应类别；'
              'val 和 test 一张都不动，保证测试口径不变。名字带 real_ 是为了以后能一键筛出这批外来样本。')
    table(doc,
          ['类别', '张数', '类别', '张数'],
          [['banana_rotten', '2', 'orange_rotten', '3'],
           ['tomato_rotten', '3', 'potato_rotten', '3'],
           ['cucumber_rotten', '3', 'tomato_fresh', '2'],
           ['orange_fresh', '2', 'apple_fresh', '1'],
           ['banana_fresh', '1', 'cucumber_fresh', '1'],
           ],
          widths=[4.4, 3.2, 4.4, 3.2], cap='表 5　实拍样本在各类别的分布（共 21 张）')

    # ================= 4 训练
    heading(doc, '4　模型训练', 1)
    heading(doc, '4.1　迁移学习方案', 2)
    para(doc, '数据集只有两千多张，从头训必然过拟合，所以用 ImageNet 预训练的 MobileNetV3-Small，'
              '换掉最后的全连接层，输出 12 类。训练分两段：前 2 轮冻结主干只训分类头，让新头先收敛；'
              '第 3 轮起解冻全部参数，学习率降到五分之一做微调。')
    para(doc, '类别不均衡用两招处理：损失函数按类别频率加权，同时用带权重的随机采样让每个 batch 类别大致均衡。'
              '这两项都在脚本参数里，可以单独关掉做对照实验。')

    heading(doc, '4.2　关键参数', 2)
    table(doc,
          ['参数', '取值', '说明'],
          [['输入尺寸', '224×224', '短边缩放到 255 后中心裁剪，保持长宽比'],
           ['batch size', '32', '8 GB 显存够用'],
           ['优化器', 'AdamW', '权重衰减 1e-4'],
           ['学习率', '3e-4 → 6e-5', '解冻主干后降为五分之一'],
           ['学习率调度', '余弦退火', '按总轮数衰减'],
           ['训练轮数', '16 轮', '前 2 轮冻结主干，第 3 轮起解冻'],
           ['背景随机化', '概率 0.4～0.7', '彩色塑料筐 / 木纹 / 托盘 / 布料，程序化生成'],
           ['同框多果', '概率 0.25～0.35', '一张图里贴 2～3 个同类果子'],
           ['霉斑叠加', '概率 0.25～0.45', '只在腐烂样本上叠白色绒状霉斑'],
           ['混合精度', '开启', '显存占用减半，速度约提升三成'],
           ['DataLoader workers', '0', 'Windows 下多进程易报内存分配失败，直接用 0'],
           ],
          widths=[3.6, 3.6, 8.8], cap='表 6　训练参数')
    para(doc, 'workers 设为 0、pin_memory 关闭，是 Windows 上的经验值：开着虽然理论更快，'
              '但这台机器上出现过 RuntimeError: bad allocation，稳定优先。')

    heading(doc, '4.3　训练命令与结果', 2)
    code(doc, [
        'python train_rand.py --epochs 16 --out runs\\mobilenet_v3_small-20261204-scene',
    ])
    para(doc, '训练完成后的权重保存在 runs/mobilenet_v3_small-20261204-scene/best.pt，验证集准确率 95.07%，'
              '测试集准确率 96.86%，宏平均 F1 为 0.972。验证集分数比纯白底训练低一个点，'
              '是因为训练时四成以上的图被贴到了彩色背景上、还叠了霉斑，题目变难了；换来的是实拍图片不再被背景颜色带偏。')
    table(doc,
          ['类别', '精确率', '召回率', 'F1'],
          [['tomato_rotten', '1.000', '1.000', '1.000'],
           ['tomato_fresh', '1.000', '1.000', '1.000'],
           ['apple_rotten', '1.000', '1.000', '1.000'],
           ['potato_rotten', '0.944', '0.927', '0.936'],
           ['potato_fresh', '0.902', '0.925', '0.914'],
           ['cucumber_rotten', '0.900', '0.947', '0.923'],
           ['整体（macro）', '0.972', '0.973', '0.972'],
           ],
          widths=[4.6, 3.8, 3.8, 3.8], cap='表 7　分类报告节选（测试集 446 张）')
    para(doc, '弱项集中在黄瓜和土豆：这两类在原始数据里样本偏少，且腐烂形态与新鲜形态的差别主要在表皮局部，'
              '模型容易只看整体颜色。六种水果的腐烂类里有四种是满分，报告里如实写了弱项，而不是只报一个总分。')

    heading(doc, '4.4　发现域差：摆拍图训练，实拍图失手', 2)
    para(doc, '测试集准确率再好，也不能说明能用在食堂。用 7 张网上找的真实腐烂水果照片去测线上服务，'
              '只有 1 张被判为腐烂，其余被判成“新鲜”甚至认错品类。热力图显示模型盯着霉斑看，结论却是新鲜，'
              '属于“看对地方、判错结论”。')
    para(doc, '原因是训练图都是白底、居中、光照均匀的小图，模型学到的是“摆拍腐烂长什么样”，而不是“食材坏成什么样”。'
              '更何况食堂的现场是彩色塑料筐、一筐好几个果子、霉斑糊在果皮上，这三件事训练图里一件都没有。')
    para(doc, '对策是背景随机化训练 train_rand.py：把白底图片当成一小块“筐里的食材”，随机贴到程序化生成的彩色背景上——'
              '塑料筐的高饱和黄、橙、红、绿、蓝，木纹桌面，不锈钢托盘，还有布料；每张图以 0.35 的概率贴 2～3 个同类果子，'
              '模拟整筐拍摄；腐烂样本以 0.45 的概率叠上白色绒状霉斑，让“长白毛”成为可学的腐烂证据。'
              '没有走按白色抠图再贴的路：切开的果子有白色果肉，一抠就把果肉一起抠掉，所以改用整图圆角软边粘贴，'
              '视觉上接近“白瓷盘里的一块食材”。另外从图库挑了 21 张真实腐烂果的照片（3.5 节）直接放进训练集，'
              '让模型在训练时就见到真实霉斑，而不是只见过合成的白毛。')
    para(doc, '这一步的代价是验证集分数变低：题目从“认白底摆拍图”变成“认筐里、盘里、糊着霉斑的果子”，'
              '分数降一点是正常的，换来的是线上真实照片的判定不再被背景颜色带跑。')

    # ================= 5 热力图
    heading(doc, '5　可解释性：Grad-CAM 热力图', 1)
    heading(doc, '5.1　原理', 2)
    para(doc, 'Grad-CAM 取最后一层卷积特征图，用目标类别的梯度做加权求和，得到一张与特征图同尺寸的热力响应，'
              '再放大叠加到原图上。热的地方就是模型做判断时看的地方。MobileNetV3-Small 最后一层特征图是 576×7×7，'
              '热力图分辨率不高，但足以说明关注区域。')

    heading(doc, '5.2　本地实现', 2)
    para(doc, '本地有 torch，直接用 pytorch-grad-cam 库，指定目标层为 features[-1]。'
              '注意要把“最终判定的类别”传进去，而不是原始概率最高的类别，否则双级判定改判之后热力图会对不上结论。')

    heading(doc, '5.3　无 torch 环境下的解析式 Grad-CAM', 2)
    para(doc, '服务器的内存限制不允许装 torch，所以热力图必须在纯 numpy 下算。'
              'MobileNetV3 的分类头是“全局平均池化 + 两层全连接”，这条链路的梯度可以写成解析式：')
    code(doc, [
        'logits = W2 · hardswish(W1 · GAP(feat) + b1) + b2',
        'd logits[c] / d feat[k] = (1/Z) · Σ_j  W1[j,k] · h\'(z_j) · W2[c,j]',
    ])
    para(doc, '导出 ONNX 时把两层全连接的权重单独存成 head.npz，推理时按上式直接算梯度，再做 ReLU、归一化和 jet 上色，'
              '结果与 autograd 版本一致。这一招让服务器在不装 torch 的情况下依然能出热力图。')

    # ================= 6 后端
    heading(doc, '6　后端服务', 1)
    heading(doc, '6.1　数据库设计', 2)
    table(doc,
          ['表', '关键字段', '说明'],
          [['user', 'id、username、password_hash、role', '三种角色：管理员、检验员、访客'],
           ['batch', 'id、code、supplier、food、arrival_date', '一个到货批次，编码形如 BT20261113-01'],
           ['record', 'id、batch_id、food、label、confidence、status、image_path、cam_path、operator、created_at',
            '每次检测一条，经手人留痕'],
           ],
          widths=[2.4, 8.2, 5.4], cap='表 8　数据表设计')
    para(doc, '状态字段只有三个取值：合格、不合格、待复核。判定逻辑集中在 decide_status() 一个函数里，'
              '改规则只需要改一处。')

    heading(doc, '6.2　鲜腐两级判定', 2)
    para(doc, '最初直接对 12 类取概率最大的那个，问题很明显：一张腐烂苹果可能被判成“香蕉·新鲜”，'
              '因为 12 个类别互相竞争，腐烂特征的分数会被同类新鲜类抢走。改成两级：先把 12 类并成“腐烂组”和“新鲜组”，'
              '用两组概率之和决定鲜腐，再在组内挑品类。')
    code(doc, [
        'p_rot  = Σ p(apple_rotten, banana_rotten, …, tomato_rotten)',
        'p_fresh= Σ p(apple_fresh, …, tomato_fresh)',
        'if p_rot >= ROT_GATE: 判为腐烂，品类取腐烂组内最大',
        'else:                 判为新鲜，品类取新鲜组内最大',
    ])
    para(doc, '阈值 ROT_GATE 默认 0.40，可用环境变量覆盖。调低提高检出率但会增加误报，调高反之。'
              '另外推理时做三视图平均（原图、水平翻转、中心放大 0.88），抵消手机拍摄的角度和构图差异。')

    heading(doc, '6.3　接口', 2)
    table(doc,
          ['接口', '方法', '作用'],
          [['/api/predict', 'POST', '接收 batch_id 与 image，返回标签、置信度、状态、Top-5 与热力图地址'],
           ['/api/try', 'POST', '只要一张图，不写台账、不关联批次，供快速试算'],
           ['/api/stats', 'GET', '返回趋势、食材统计、供应商统计、状态分布'],
           ['/export.csv', 'GET', '按当前筛选条件导出 CSV'],
           ['/review/<id>', 'POST', '人工改判，写入复核人'],
           ['/batch/new', 'POST', '直接写 batch 表，新建到货批次'],
           ],
          widths=[4.2, 2.4, 9.4], cap='表 9　主要接口')
    para(doc, '接口返回统一带 ok 字段，失败时给 error 文本，前端据此提示，不把异常栈暴露给用户。')

    heading(doc, '6.4　台账、复核与导出', 2)
    para(doc, '置信度低于 0.6 的记录自动标为“待复核”，台账页高亮显示，检验员可以改判为合格或不合格，'
              '原判定保留、复核人入库。导出时把批次、供应商、食材中文名、置信度、状态、复核人、经手人、时间一起写出，'
              'CSV 前面加 BOM，避免 Excel 打开中文乱码。')

    # ================= 7 前端
    heading(doc, '7　前端界面', 1)
    heading(doc, '7.1　页面结构', 2)
    para(doc, '检测页做成“上传 → 推理 → 结论”三段流程条，节点在未开始、进行中、完成三种状态下变色，'
              '让人一眼知道现在走到哪一步。下方左右两栏：左边选批次、上传照片，右边出结论、概率条和热力图。')

    heading(doc, '7.2　双主题', 2)
    para(doc, '整套颜色抽成 CSS 变量，深色为默认：背景接近纯黑，强调色是柠檬绿，适合投屏；'
              '浅色为白底黑字加一档深绿，适合打印和截图放进报告。顶栏按钮一键切换，'
              '选择存进 localStorage，下次打开保持；也可以用 ?theme=light 或 ?theme=dark 直接指定，方便截图。')
    table(doc,
          ['变量', '深色', '浅色'],
          [['--bg', '#070907', '#F7F7F4'],
           ['--panel', '#0E120D', '#FFFFFF'],
           ['--ink', '#F1F5F0', '#0C0E0C'],
           ['--accent', '#C8F94E', '#1C6B39'],
           ],
          widths=[3.4, 6.6, 6.6], cap='表 10　主题变量')

    heading(doc, '7.3　交互细节', 2)
    bullet(doc, '批次默认选中最近一个，不用每次手动点。')
    bullet(doc, '食材名做中英映射：orange→橙子、apple→苹果、cucumber→黄瓜、potato→土豆、tomato→番茄、banana→香蕉，批次下拉、台账、看板、CSV 统一生效。')
    bullet(doc, '批次下拉框上方有“+ 新建批次”内联小表单，填编码、供应商、品类、到货日期，直接写 batch 表，不用跳页。')
    bullet(doc, '全站基准字号 17 px，标题 40～60 px；删掉了过去那种 12 px 全大写的英文眉标，投屏时后排也看得清。')

    heading(doc, '7.4　快测页：不选批次也能测', 2)
    para(doc, '批次是台账的要求，不是模型的要求。想随手试一张图，却要先建批次、填供应商、选品类，很不顺手。'
              '所以单独做了一个「快测」页（/try）：传图就出结论、概率分布和热力图，不碰批次表，也不写台账。')
    para(doc, '接口 /api/try 只接收图片，返回结构比正式检测少一个批次字段，其余完全一致；图片仍然落盘（uploads/try/日期/），'
              '方便回看，但不会进入统计和导出。正式检测页保留批次，是因为看板要按供应商、按批次统计不合格率，'
              '没有批次就没法追溯是哪一批货出的问题。')
    para(doc, '顺带补了批次编码校验：只允许字母、数字、点和横线，2～32 位。之前有人把一整句 SQL 粘进批次名，'
              '虽然参数化查询让它只变成一个普通字符串，但界面上出现这种东西也不合适。')

    # ================= 8 本地演示
    heading(doc, '8　本地演示部署', 1)
    heading(doc, '8.1　一键启动', 2)
    para(doc, '桌面放了一个批处理脚本，双击后依次检查 MySQL 服务、等待 3306 端口、启动 Flask 并打开浏览器。'
              '答辩现场最怕的是环境出问题，所以脚本里对每一步都做了等待和提示，失败时把窗口留着让人看日志。')
    code(doc, [
        'check MySQL80 服务 → 未启动则 net start MySQL80（必要时提权）',
        '等待 127.0.0.1:3306 可连接（最多 24 秒）',
        '启动 app.py，端口 5050，CPU 模式约 1.8 秒一张',
        '打开 http://127.0.0.1:5050 ，账号 admin / 123456',
    ])
    para(doc, '另外提供 GPU 加速版脚本，显存空闲时用 CUDA 推理，单张约 0.1 秒。端口用 5050 是为了避开另一个项目占用的 5000。')

    heading(doc, '8.2　演示数据', 2)
    para(doc, '为了让看板有内容，用真实模型推理结果生成演示台账：12 个批次（BT20261113-01 至 BT20261113-12），'
              '共 168 条记录，其中合格 115 条、不合格 46 条、待复核 7 条。每条记录的时间按近 14 天随机分布，'
              '这样趋势图是满的，不会出现一条直线。')
    para(doc, '这里踩过一个坑：灌数脚本一开始用批次日期做基准往前倒推，结果全部落在 14 天窗口之外，趋势图一片空白；'
              '改成以当天为基准倒推才正常。')

    # ================= 9 服务器
    heading(doc, '9　服务器部署', 1)
    heading(doc, '9.1　约束与方案', 2)
    para(doc, '服务器是一台 2 核 1.8 GB 内存的云主机，同一台机器上还跑着别的生产容器。使用文档明确禁止安装 torch、'
              'transformers、opencv 这类重依赖，因此不能把本地那套原样搬上去。方案是把模型导出成 ONNX，'
              '用 ONNX Runtime 推理，热力图用解析式梯度计算，整个进程只吃一百多兆内存。')

    heading(doc, '9.2　导出 ONNX', 2)
    para(doc, '导出脚本让模型同时输出 logits 和最后一层卷积特征，opset 用 17。分类头权重另外存成 npz，'
              '供解析式热力图使用；元信息只保留类别顺序、输入尺寸和归一化参数，原来 13 MB 的元信息缩到几百字节。')
    table(doc,
          ['产物', '大小', '作用'],
          [['mobilenet_v3_small.onnx', '302,651 B', '主干与分类头的计算图'],
           ['mobilenet_v3_small.onnx.data', '6,094,112 B', '外部权重'],
           ['mobilenet_v3_small.head.npz', '2.4 MB', '两层全连接权重，算梯度用'],
           ['mobilenet_v3_small.meta.json', '< 1 KB', '类别、尺寸、归一化'],
           ],
          widths=[6.6, 4.0, 5.4], cap='表 11　ONNX 产物')

    heading(doc, '9.3　服务与进程守护', 2)
    code(doc, [
        '/etc/systemd/system/freshlens.service',
        '  Environment=SHIAN_PUBLIC=1 SHIAN_ENGINE=onnx CONF_THRESHOLD=0.6',
        '  ExecStart=venv/bin/gunicorn -w 1 --threads 4 -b 172.20.0.1:5077 --timeout 120 app:app',
        '  MemoryMax=420M   Restart=always',
    ])
    para(doc, '服务只监听内网地址 172.20.0.1，不直接对外，外部流量统一走反向代理。'
              '实测常驻内存约 105 MB，远低于 420 MB 上限，宿主机可用内存始终还有六百多兆。')

    heading(doc, '9.4　反向代理与证书', 2)
    para(doc, '80 和 443 已经被另一个容器占用，真正的入口是那个容器里的 nginx，所以不能直接在宿主机装 nginx。做法是在挂载目录里新增一个站点片段，'
              '让容器里的 nginx 引入它：80 端口只放行证书验证并跳转 443，443 用新签的证书转发到 172.20.0.1:5077。'
              '改配置前先备份，改完用 nginx -t 检查再 reload，只重启容器不做 down/up。')
    code(doc, [
        'certbot certonly --webroot -w /opt/recallask/acme -d freshlens.therecall.xyz',
        '# 证书到期 2027-02-25，续期后复制到 /opt/recallask/certs/ 并 reload',
    ])
    para(doc, '域名解析一条 A 记录：freshlens → 47.109.111.100，生效后 https://freshlens.therecall.xyz 可直接访问。')

    heading(doc, '9.5　免登录', 2)
    para(doc, '演示场景希望打开即用，所以加了公共模式：环境变量 SHIAN_PUBLIC=1 时，没有会话的请求自动以“访客”身份放行，'
              '操作记录里经手人就写“访客”。这里有过一个 bug：访客的用户 id 一开始写成 0，模板用 if session.uid 判断是否登录，'
              '0 被判为假，导致整条导航栏不显示；改成 -1 才正常。')

    # ================= 10 迭代
    heading(doc, '10　上线效果与局限', 1)
    heading(doc, '10.1　用一张真实照片验收', 2)
    para(doc, '最能说明问题的不是测试集分数，而是一张手机随手拍的图：四个番茄放在黄色塑料筐里，'
              '其中两三个已经长满白色霉层，果蒂处发黑。这张图不参与任何训练和调参，直接打到线上接口，看返回什么。')
    para(doc, '纯白底训练出来的模型给的是“香蕉·新鲜 77.70%，合格”——它把黄色筐当成了香蕉，'
              '把白色霉层当成了反光，结论是完全错误的，而且状态还是“合格”，不会触发人工复核，这是最危险的失败方式。')
    para(doc, '换成新的训练方式和权重、并把 21 张实拍图补进训练集后，同一张图返回“变质，置信度 59.3%，待复核”：鲜腐判对了，'
              '置信度差一点没到 60%，自动转人工复核，不会再被当成合格品放过。品类仍被判成橙子（番茄的概率只有 9.0%），'
              '说明跨场景的品类识别还没解决，但状态这一层已经能兜住。')
    table(doc,
          ['指标', '白底训练', '现在的模型'],
          [['鲜腐判定', '新鲜（错）', '变质（对）'],
           ['置信度', '77.70%', '59.34%'],
           ['台账状态', '合格（危险）', '待复核（转人工）'],
           ['品类', '香蕉（错）', '橙子（错，番茄概率 9.0%）'],
           ['同域测试集', '96.19%', '96.86%'],
           ],
          widths=[3.6, 5.6, 6.8], cap='表 12　同一张实拍图的判定对比')

    heading(doc, '10.2　还存在的局限', 2)
    para(doc, '一是品类识别。白底单果训练出来的模型，看到一筐果子时容易被背景色和整体色调带偏，'
              '把番茄认成橙子、把苹果认成香蕉。品类错了在台账里还能靠批次纠正（记录里的食材取自批次），'
              '但界面上确实会显示错误的品类名。')
    para(doc, '二是置信度偏保守。实拍图的置信度普遍低于同域测试图，大部分会落进“待复核”，'
              '好处是不会漏放，坏处是人工复核的工作量上去了。')
    para(doc, '三是覆盖面。数据集只有 6 种果蔬，食堂常见的青菜、豆制品、肉类都没有，换品类必须重新采集训练。')
    para(doc, '这三点都只能靠真实样本解决。这次已经从图库挑了 21 张补进训练集，霉番茄那一张的置信度抬到了 59.3%，'
              '还差一点没越过 60% 的线；要稳定过关，最好每个类别自己拍 30～50 张，包含后厨灯光、餐盘、混装、'
              '局部特写与远景，放进 train 对应目录重训即可，评测脚本和导出流程都不用改。')

    # ================= 11 常见问题
    heading(doc, '11　常见问题与排查', 1)
    table(doc,
          ['现象', '原因', '处理'],
          [['启动报 Can\'t connect to MySQL', 'MySQL80 服务未启动', '管理员身份 net start MySQL80'],
           ['页面中文变问号', '数据库或连接字符集不是 utf8mb4', '建库时指定字符集，连接串加 charset=utf8mb4'],
           ['导出 CSV 在 Excel 里乱码', '没有 BOM', '写文件时用 utf-8-sig'],
           ['训练报 bad allocation', 'Windows 下 DataLoader 多进程', 'workers 设为 0，关闭 pin_memory'],
           ['部署 venv 创建失败', '缺 python3-venv', 'apt install python3-venv 后重建'],
           ['SSH 命令被引号吃掉', 'PowerShell 多层引号转义', '本地写 .sh，scp 上传，sed 去 CR，再 bash 执行'],
           ['传输大文件中断', '网络抖动', '改为逐文件传输，失败后重试，不整体重放'],
           ['趋势图全是 0', '演示数据日期在窗口外', '灌数基准改用当天倒推'],
           ['导航栏整条消失', '访客 uid 被当成假值', '访客 uid 用 -1'],
           ],
          widths=[6.0, 5.0, 5.0], cap='表 13　问题排查表')

    # ================= 12 验收
    heading(doc, '12　验收清单与答辩要点', 1)
    heading(doc, '12.1　验收清单', 2)
    table(doc,
          ['检查项', '通过标准'],
          [['环境', '双击桌面脚本，浏览器自动打开 5050，登录后看到检测页'],
           ['检测', '上传一张图片，3 秒内出类别、置信度、热力图，台账多一条记录'],
           ['快测', '打开 /try 传图即出结果，不选批次，台账条数不变'],
           ['复核', '低置信记录标为待复核，可改判，复核人写入'],
           ['看板', '趋势、饼图、两张横向条形图都有数据，切换主题颜色正确'],
           ['导出', 'CSV 用 Excel 打开中文正常，字段齐全'],
           ['线上', 'https://freshlens.therecall.xyz 免登录可检测，返回 200'],
           ['四件套', '源码、报告、答辩 PPT、过程材料齐全，数字一致'],
           ],
          widths=[3.4, 12.6], cap='表 14　验收清单')

    heading(doc, '12.2　答辩时可能被问到的问题', 2)
    para(doc, '一是“数据从哪来、是不是自己拍的”。答：公开实拍数据集，CC BY 4.0，来源和许可写在报告里；'
              '同时承认它的局限是白底摆拍，因此另做了背景随机化和实拍评测。')
    para(doc, '二是“测试准确率是不是虚高”。答：第一版确实虚高，测试集有 66.1% 与训练集近重复，'
              '按原图重切后重新训练，现在的数字是干净的。主动讲这件事，比被问出来强。')
    para(doc, '三是“热力图说明什么”。答：说明模型关注区域是否落在霉斑、变色、凹陷上；'
              '但也如实说明出现过“看对地方、判错结论”的情况，原因是分类头对腐烂特征的判别力不足。')
    para(doc, '四是“服务器为什么不用 torch”。答：内存只有 1.8 GB，还要和其他服务共存，'
              '导出 ONNX 后进程只占一百多兆，热力图用解析梯度算，效果与 torch 版一致。')

    # 附录
    heading(doc, '附录 A　关键命令速查', 1)
    code(doc, [
        '# 训练（强增强 + 标签平滑）',
        'python train.py --epochs 30 --strong-aug --label-smoothing 0.1',
        '',
        '# 背景随机化训练',
        'python train_rand.py --epochs 12 --bg-prob 0.6',
        '',
        '# 导出 ONNX',
        'python scripts\\export_onnx.py runs\\<实验名>\\best.pt',
        '',
        '# 本地启动',
        '一键启动-食安慧眼.bat',
        '',
        '# 服务器重启服务',
        'systemctl restart freshlens ; systemctl status freshlens',
        '',
        '# 服务器灌演示数据',
        'cd /opt/freshlens && SHIAN_PUBLIC=1 SHIAN_ENGINE=onnx venv/bin/python scripts/seed_server.py --reset',
    ])

    doc.save(str(OUT))
    print('saved', OUT, OUT.stat().st_size)


if __name__ == '__main__':
    build()


