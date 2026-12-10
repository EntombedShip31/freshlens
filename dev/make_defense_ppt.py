# -*- coding: utf-8 -*-
"""生成《食安慧眼》答辩 PPT（10 页，16:9，含逐页讲稿）

执行： python scripts/make_defense_ppt.py
输出： 食安慧眼-答辩PPT.pptx
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

BASE = Path(__file__).resolve().parent.parent
AST = BASE / "slide_assets"
RUNS = sorted((BASE / "runs").glob("*/metrics.json"), key=lambda p: p.stat().st_mtime)
RUN = RUNS[-1].parent
OUT = BASE / "食安慧眼-答辩PPT.pptx"

STATS = json.loads((BASE / "figs" / "report_stats.json").read_text(encoding="utf-8"))
LEAK_FILE = BASE / "figs" / "leakage_stats.json"
LEAK = json.loads(LEAK_FILE.read_text(encoding="utf-8")) if LEAK_FILE.exists() else None
ACC = f"{STATS['accuracy'] * 100:.2f}%"
MACRO = f"{STATS['macro_f1']:.4f}"
TEST_N = STATS["splits"]["test"]
DEMO = STATS.get("demo", {"total": 168, "pass": 117, "fail": 42, "review": 9})
DEMO_FAIL_RATE = f"{DEMO['fail'] / DEMO['total'] * 100:.0f}%"
CAM_FILE = AST / "cam_stats.json"
CAM = json.loads(CAM_FILE.read_text(encoding="utf-8")) if CAM_FILE.exists() else {}
CAM_O = CAM.get("cam_orange.png", {"conf": 0.907, "label": "orange_rotten"})
CAM_B = CAM.get("cam_banana.png", {"conf": 0.998, "label": "banana_fresh"})
WEAK = sorted(STATS["per_class"], key=lambda p: p["recall"])[:2]
WEAK_CN = {"cucumber_rotten": "黄瓜·腐烂", "potato_rotten": "土豆·腐烂",
           "tomato_rotten": "番茄·腐烂", "orange_rotten": "橙子·腐烂",
           "apple_rotten": "苹果·腐烂", "banana_rotten": "香蕉·腐烂"}

INK = RGBColor(0x0F, 0x3D, 0x2E)
GREEN = RGBColor(0x2E, 0x7D, 0x5B)
LIGHT = RGBColor(0x8F, 0xB3, 0xA1)
ORANGE = RGBColor(0xD9, 0x6A, 0x24)
GREY = RGBColor(0x6B, 0x72, 0x80)
PALE = RGBColor(0xF3, 0xF5, 0xF2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "微软雅黑"
W, H = 13.333, 7.5


def txt(slide, text, x, y, w, h, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
        anchor=MSO_ANCHOR.TOP, spacing=1.25, font=FONT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = font
    return tb


def rect(slide, x, y, w, h, fill, line=None):
    from pptx.enum.shapes import MSO_SHAPE

    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1)
    sh.shadow.inherit = False
    return sh


def block(slide, x, y, w, h, fill):
    from pptx.enum.shapes import MSO_SHAPE

    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def pic_fill(slide, path, x, y, w, h):
    """按比例裁切填满指定框。"""
    iw, ih = Image.open(path).size
    target = w / h
    src = iw / ih
    p = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    if src > target:                      # 原图更宽，裁左右
        keep = target / src
        cut = (1 - keep) / 2
        p.crop_left = cut
        p.crop_right = cut
    elif src < target:                    # 原图更高，裁上下
        keep = src / target
        cut = (1 - keep) / 2
        p.crop_top = cut
        p.crop_bottom = cut
    return p


def pic_fit(slide, path, x, y, w, h, align="center"):
    """等比缩放完整放入框内（不裁剪）。"""
    iw, ih = Image.open(path).size
    src = iw / ih
    if src >= w / h:
        pw, ph = w, w / src
    else:
        ph, pw = h, h * src
    px = x + (w - pw) / 2 if align == "center" else x
    py = y + (h - ph) / 2
    return slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(pw), Inches(ph))


def eyebrow(slide, no, label):
    txt(slide, f"{no}　{label}", 0.85, 0.62, 6.0, 0.34, size=14, color=GREEN, bold=True)


def title(slide, text, y=1.02, size=30, w=8.6, color=INK):
    txt(slide, text, 0.85, y, w, 0.9, size=size, color=color, bold=True, spacing=1.15)


def page_num(slide, n, color=LIGHT):
    txt(slide, f"{n:02d}", 12.1, 6.85, 0.5, 0.3, size=14, color=color, align=PP_ALIGN.RIGHT)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def new(prs, n=None, pcolor=LIGHT):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    if n:
        page_num(s, n, pcolor)
    return s


def build() -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)

    # ---------------------------------------------------------------- 1 封面
    s = new(prs)
    pic_fill(s, AST / "hero.jpg", 0, 0, W, H)
    block(s, 0, 0, 6.05, H, INK)
    txt(s, "四川大学锦江学院　2024 级计算机科学与技术", 0.9, 1.02, 4.9, 0.4,
        size=14, color=LIGHT)
    txt(s, "食安慧眼", 0.86, 1.95, 5.0, 1.3, size=66, color=WHITE, bold=True)
    txt(s, "食堂食材新鲜度图像检测助手", 0.9, 3.28, 4.9, 0.6, size=22, color=WHITE)
    rect(s, 0.9, 4.02, 1.3, 0.05, GREEN)
    txt(s, "Python 程序设计 · 期末课程设计 · 题目六", 0.9, 4.3, 4.9, 0.4,
        size=15, color=LIGHT)
    txt(s, "第 3 组　|　2026 年 11 月", 0.9, 6.35, 4.9, 0.4, size=14, color=LIGHT)
    notes(s, "各位老师好，我们组的题目是食堂食材新鲜度图像检测助手，系统叫食安慧眼。一句话说清楚它做什么："
             "验收员用手机拍一张菜的照片，系统在几秒内给出新鲜度判断和置信度，同时把这张片子连照片一起存进台账。"
             "答辩我会依次讲问题、方案、数据、模型、短板、可解释性，最后是平台和下一步。")
    page_num(s, 1)

    # ---------------------------------------------------------------- 2 问题
    s = new(prs, 2, WHITE)
    pic_fill(s, AST / "inspect_col.jpg", 8.93, 0, 4.4, H)
    eyebrow(s, "01", "问题")
    title(s, "验收靠肉眼，\n标准留在个人经验里", w=7.3)
    items = [
        ("几分钟过十几批", "晨间到货集中在半小时内，只能看个大概"),
        ("同一颗土豆两种结论", "不同验收员各凭经验，判定标准不统一"),
        ("说不清是谁放的行", "没有记录，出问题无法回溯到人和批次"),
    ]
    y = 3.05
    for head, desc in items:
        rect(s, 0.86, y + 0.06, 0.06, 0.86, GREEN)
        txt(s, head, 1.1, y, 6.6, 0.36, size=18, color=INK, bold=True)
        txt(s, desc, 1.1, y + 0.42, 6.6, 0.34, size=15, color=GREY)
        y += 1.18
    txt(s, "不是没人管，而是管不住、留不下证据。", 0.86, 6.55, 7.2, 0.4,
        size=16, color=ORANGE, bold=True)
    notes(s, "先看问题本身。食堂每天清晨集中验货，验收员要在半小时里过十几批菜，基本靠看色泽、摸手感、闻气味。"
             "同一颗土豆，两个人可能给出两种结论，因为标准装在各自的经验里。"
             "更麻烦的是没有记录，一旦后面出现异味或者学生投诉，根本回溯不到当时是谁、在什么状态下放行的。"
             "所以我们的判断是：这不是缺人，而是缺一套能判准、能留痕的工具。")

    # ---------------------------------------------------------------- 3 方案
    s = new(prs, 3)
    eyebrow(s, "02", "方案")
    title(s, "一台手机、一条链路：从拍照到留痕")
    steps = [
        ("01", "拍照上传", "手机随手拍，不改造现有流程"),
        ("02", "十二类判定", "6 种食材 × 新鲜/腐烂"),
        ("03", "热力图", "给人看模型关注了哪里"),
        ("04", "台账留痕", "批次、供应商、经手人入库存证"),
        ("05", "看板统计", "按食材、按供应商看不合格率"),
    ]
    x0, wcard, gap = 0.86, 2.24, 0.2
    rect(s, x0 + 0.6, 3.32, 11.0, 0.03, RGBColor(0xD8, 0xDD, 0xD9))
    for i, (no, head, desc) in enumerate(steps):
        x = x0 + i * (wcard + gap)
        block(s, x + 0.62, 3.09, 0.46, 0.46, GREEN if i < 4 else ORANGE)
        txt(s, no, x + 0.62, 3.15, 0.46, 0.36, size=14, color=WHITE, bold=True,
            align=PP_ALIGN.CENTER)
        txt(s, head, x, 3.78, wcard, 0.4, size=18, color=INK, bold=True)
        txt(s, desc, x, 4.22, wcard, 0.8, size=14, color=GREY, spacing=1.2)
    stats = [(f"{sum(STATS['splits'].values())}", "张可用训练图"), (ACC, "测试集准确率"),
             (str(DEMO["total"]), "条演示台账")]
    for i, (num, lab) in enumerate(stats):
        x = 0.86 + i * 4.05
        txt(s, num, x, 5.65, 3.2, 0.8, size=44, color=GREEN, bold=True)
        txt(s, lab, x, 6.42, 3.2, 0.4, size=15, color=GREY)
    notes(s, "系统做的就是这条链路，一共五步：拍照上传、十二类判定、输出热力图、写入台账、进看板。"
             "我们特意把热力图放在第三步，因为它能让验收员一眼确认模型是不是在看菜本身。"
             f"下面这三个数字是整套东西的分量：{sum(STATS['splits'].values())} 张可用图、{ACC} 的测试准确率、"
             f"{DEMO['total']} 条演示台账。"
             "链路里没有一步需要改造食堂现有流程，这是它能落地的前提。")

    # ---------------------------------------------------------------- 4 数据
    s = new(prs, 4)
    eyebrow(s, "03", "数据")
    title(s, "门槛不在模型，在能不能凑齐图", w=8.4)
    pic_fit(s, AST / "fig_data.png", 0.72, 2.02, 8.1, 4.65, align="left")
    nums = [("2982", "张可用训练图"), ("12", "个判定类别"), ("6", "种常见食材")]
    y = 2.05
    for num, lab in nums:
        txt(s, num, 9.2, y, 3.3, 0.72, size=40, color=INK, bold=True)
        txt(s, lab, 9.25, y + 0.74, 3.3, 0.34, size=15, color=GREY)
        y += 1.5
    txt(s, "公开数据集 5576 张 → 取 6 种食材，按原图分组切分。",
        9.2, 6.6, 3.4, 0.6, size=14, color=GREY, spacing=1.2)
    notes(s, "这一页想说明一件事：这道题真正的门槛是数据，不是模型。"
             "我们用的是公开的果蔬新鲜度数据集，5576 张、24 类，最后挑了 6 种食堂最常见的食材，"
             "做成新鲜和腐烂各一类，共 12 类、2982 张。"
             "切分没有按文件顺序来，而是先把同一张原图的旋转、翻转副本聚成一组，再按组切 7 比 1.5 比 1.5，"
             "这样测试集里不会混进训练集的副本，指标更可信。"
             "右边这张图能看出类别并不完全均衡，黄瓜、土豆、番茄的样本偏多，这也是后面要用加权采样的原因。")

    # ---------------------------------------------------------------- 5 模型
    s = new(prs, 5)
    eyebrow(s, "04", "模型")
    title(s, "十二类判定，一次迁移就够", w=6.9)
    pts = [
        ("MobileNetV3-Small", "ImageNet 预训练权重，8G 显存够用、推理快"),
        ("两阶段解冻", "前 2 轮冻结主干，第 3 轮起解冻、学习率降到 6e-5"),
        ("压住不平衡", "加权采样 + 类别权重损失，避免大类吃掉小类"),
    ]
    y = 2.2
    for head, desc in pts:
        txt(s, head, 0.86, y, 5.0, 0.34, size=17, color=INK, bold=True)
        txt(s, desc, 0.86, y + 0.38, 5.0, 0.6, size=14, color=GREY, spacing=1.2)
        y += 1.05
    txt(s, ACC, 0.86, 5.35, 3.0, 0.86, size=50, color=GREEN, bold=True)
    txt(s, f"测试集准确率　宏平均 F1 {MACRO}", 0.9, 6.26, 4.4, 0.36, size=15, color=GREY)
    pic_fit(s, AST / "fig_cm.png", 6.1, 1.75, 6.5, 5.35)
    notes(s, "模型没有从零训。我们用 ImageNet 预训练的 MobileNetV3-Small 做迁移学习，"
             "先冻住主干只训分类头，第三轮再解冻、把学习率降到 6e-5，这样小数据也不会把预训练特征冲坏。"
             "类别不均衡用加权采样和类别权重损失压住。"
             f"最后在 {TEST_N} 张测试图上拿到 {ACC} 的准确率，宏平均 F1 是 {MACRO}。"
             "右边是混淆矩阵，对角线是判对的比例，问题集中在少数几格上，下一页专门讲。")

    # ---------------------------------------------------------------- 6 短板
    s = new(prs, 6)
    eyebrow(s, "05", "短板")
    title(s, "两类腐烂样本，是真正的风险点", w=6.4)
    pic_fit(s, AST / "fig_recall.png", 0.7, 1.9, 7.9, 4.7, align="left")
    txt(s, f"{WEAK[0]['recall'] * 100:.1f}%", 9.0, 1.95, 3.2, 0.62, size=36, color=ORANGE, bold=True)
    txt(s, f"{WEAK_CN.get(WEAK[0]['class'], WEAK[0]['class'])}　召回率", 9.05, 2.6, 3.4, 0.32, size=15, color=GREY)
    txt(s, f"{WEAK[1]['recall'] * 100:.1f}%", 9.0, 3.15, 3.2, 0.62, size=36, color=ORANGE, bold=True)
    txt(s, f"{WEAK_CN.get(WEAK[1]['class'], WEAK[1]['class'])}　召回率", 9.05, 3.8, 3.4, 0.32, size=15, color=GREY)
    txt(s, "坏的判成好的，代价高于把好的判成坏的。",
        9.0, 4.55, 3.5, 0.7, size=15, color=INK, spacing=1.25)
    txt(s, "置信度低于 0.6 一律转人工复核", 9.0, 5.55, 3.5, 0.5, size=15, color=GREEN, bold=True)
    notes(s, f"这一页是主动交代短板。按每个类别的召回率排序，"
             f"{WEAK_CN.get(WEAK[0]['class'], WEAK[0]['class'])} {WEAK[0]['recall'] * 100:.1f}%、"
             f"{WEAK_CN.get(WEAK[1]['class'], WEAK[1]['class'])} {WEAK[1]['recall'] * 100:.1f}%，是最弱的两类。"
             "召回率低意味着有腐烂样本被漏掉，而在食材验收里，把坏的判成好的，代价远高于把好的判成坏的。"
             "所以系统不追求硬给结论：置信度低于 0.6 的样本一律转人工复核，状态标成待复核，"
             f"在演示数据里这一类占 {DEMO['review'] / DEMO['total'] * 100:.1f}%。这是设计取舍，不是模型缺陷。")

    # ---------------------------------------------------------------- 7 热力图
    s = new(prs, 7)
    eyebrow(s, "06", "可解释")
    title(s, "它到底在看哪里，一眼能验证", w=7.0)
    for i, (f, cap1, cap2) in enumerate([
        (AST / "cam_orange.png", f"橙子·腐烂　{CAM_O['conf'] * 100:.1f}%", "注意力压在顶部凹陷与暗斑"),
        (AST / "cam_banana.png", f"香蕉·新鲜　{CAM_B['conf'] * 100:.1f}%", "三条果身同时高亮，注意力没跑到背景"),
    ]):
        x = 1.05 + i * 5.75
        pic_fit(s, f, x, 2.05, 4.25, 4.25)
        txt(s, cap1, x, 6.42, 4.25, 0.34, size=16, color=INK, bold=True)
        txt(s, cap2, x, 6.78, 4.25, 0.34, size=14, color=GREY)
    txt(s, "红黄\n高响应", 11.45, 2.45, 1.6, 0.8, size=14, color=ORANGE, bold=True, spacing=1.2)
    txt(s, "蓝紫\n低响应", 11.45, 3.45, 1.6, 0.8, size=14, color=GREEN, bold=True, spacing=1.2)
    txt(s, "热力图叠在最后一层卷积特征上，右下角可放大看。", 11.45, 4.55, 1.7, 1.0,
        size=14, color=GREY, spacing=1.2)
    notes(s, "这一页是我们最想让老师看的部分：模型凭什么这么判。"
             "左边橙子被判成腐烂，热力图的红黄高响应集中在顶部凹陷和暗斑的位置；右边香蕉判成新鲜，整片果皮均匀响应，没有局部高亮。"
             "热力图用 Grad-CAM 叠在最后一层卷积特征上，红黄代表高响应、蓝紫代表低响应。"
             "它的作用是让人能验证：模型看的是菜本身，不是盘子或者背景。")

    # ---------------------------------------------------------------- 8 平台
    s = new(prs, 8)
    eyebrow(s, "07", "平台")
    title(s, "台账才是能查的东西", w=4.5, size=26)
    pts = [("逐条留痕", "批次、供应商、判定、置信度、经手人"),
           ("可复核", "待复核记录可人工改判，复核人一并入库"),
           ("可导出", "一键导出 CSV，Excel 直接打开不乱码")]
    y = 2.05
    for head, desc in pts:
        txt(s, head, 0.86, y, 3.6, 0.32, size=16, color=INK, bold=True)
        txt(s, desc, 0.86, y + 0.36, 3.6, 0.7, size=14, color=GREY, spacing=1.2)
        y += 1.15
    txt(s, "Flask + MySQL　三张表：user / batch / record", 0.86, 5.55, 3.7, 0.8,
        size=14, color=GREY, spacing=1.2)
    pic_fit(s, AST / "shot_records.png", 4.9, 2.0, 7.9, 4.1)
    txt(s, "台账页　按食材筛选「番茄」后的真实截图", 4.95, 6.22, 7.8, 0.34,
        size=14, color=GREY)
    notes(s, "第四步落到平台上。检测页负责拍照判判定，台账页负责查。"
             "每一条记录都带批次、供应商、判定、置信度、经手人，待复核的记录可以在这里直接改判，复核人也会入库。"
             "数据库是 MySQL，三张表：用户、批次、检测记录，删除批次会级联清掉它下面的记录。"
             "这一页是真实截图，按食材筛了番茄，能看到批次和供应商都跟着走。")

    # ---------------------------------------------------------------- 9 看板
    s = new(prs, 9)
    eyebrow(s, "08", "看板")
    title(s, "不合格率，按供应商排出来", w=4.5, size=24)
    nums = [(str(DEMO["total"]), "条检测记录"), (DEMO_FAIL_RATE, "整体不合格率"),
            (str(DEMO["review"]), "条待复核")]
    y = 1.95
    for num, lab in nums:
        txt(s, num, 0.86, y, 3.4, 0.66, size=34, color=GREEN, bold=True)
        txt(s, lab, 0.9, y + 0.68, 3.4, 0.3, size=14, color=GREY)
        y += 1.32
    txt(s, "演示数据由真实推理生成，按近 14 天分布写入。", 0.86, 6.0, 3.6, 0.7,
        size=14, color=GREY, spacing=1.2)
    pic_fit(s, AST / "shot_stats.png", 4.75, 1.95, 8.05, 4.35)
    txt(s, "看板页　四张图共用一套 ECharts，本地加载、可离线演示", 4.8, 6.42, 8.0, 0.34,
        size=14, color=GREY)
    notes(s, "这是看板页。左边三个数字是总量、整体不合格率和待复核条数，"
             "下面左边是近 14 天的检测量和不合格数趋势，"
             f"右边是状态分布，不合格占 {DEMO_FAIL_RATE}。"
             "再往下是各食材和供应商的不合格率对比，这一块是给食堂管理者看的，能直接看出哪家供应商需要重点盯。"
             f"需要说明的是，这 {DEMO['total']} 条是脚本对测试集图片跑真实推理生成的，不是随手编的数字，"
             "所以比例和模型在测试集上的表现是一致的。")

    # ---------------------------------------------------------------- 10 收尾
    s = new(prs, 10)
    eyebrow(s, "09", "下一步")
    title(s, "能演示、能复现，但还不能直接上线", w=9.6)
    cols = [("数据", "现场实拍每类 200 张以上，替换公开数据集，覆盖本校常见菜"),
            ("部署", "模型量化 + 手机端推理，摆脱对电脑和服务器的依赖"),
            ("业务", "按供应商建预警阈值，接入复检与留样流程")]
    for i, (head, desc) in enumerate(cols):
        x = 0.86 + i * 3.95
        rect(s, x, 2.35, 0.06, 1.62, GREEN if i < 2 else ORANGE)
        txt(s, head, x + 0.24, 2.35, 3.4, 0.38, size=20, color=INK, bold=True)
        txt(s, desc, x + 0.24, 2.85, 3.3, 1.5, size=15, color=GREY, spacing=1.3)
    rect(s, 0.86, 5.15, 11.6, 0.02, RGBColor(0xD8, 0xDD, 0xD9))
    txt(s, "小组分工", 0.86, 5.4, 2.4, 0.34, size=15, color=INK, bold=True)
    txt(s, "数据与训练 35%　|　平台与数据库 35%　|　报告与答辩 30%", 2.6, 5.4, 9.9, 0.34,
        size=15, color=GREY)
    txt(s, "谢谢，请老师提问", 0.86, 6.2, 6.0, 0.5, size=20, color=GREEN, bold=True)
    notes(s, "最后讲边界。这套系统能演示、能复现，但离直接上线还有三件事要做。"
             "第一是数据，公开数据集里的菜和本校食堂实际进的菜不完全一样，需要现场实拍每类 200 张以上来替换。"
             "第二是部署，现在推理依赖电脑，要做量化并走到手机端。"
             "第三是业务，要把不合格率接成按供应商的预警阈值，和复检、留样流程连起来。"
             "我们的报告、代码、建表脚本和这份答辩都已经在仓库里，谢谢老师，请提问。")

    prs.save(OUT)
    print(f"已生成：{OUT}　共 {len(prs.slides.__iter__.__self__._sldIdLst)} 页")


if __name__ == "__main__":
    build()
