# -*- coding: utf-8 -*-
"""生成《食安慧眼平台 MySQL 建表与部署说明》Word 文档

执行：  python scripts/make_mysql_docx.py
输出：  食安慧眼-MySQL建表与部署说明.docx
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "食安慧眼-MySQL建表与部署说明.docx"

SONG, HEI, KAI, MONO = "宋体", "黑体", "楷体", "Consolas"


def set_run_font(run, name: str, size: float, bold=False, mono=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = "Times New Roman" if not mono else MONO
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), MONO if mono else "Times New Roman")
    rf.set(qn("w:hAnsi"), MONO if mono else "Times New Roman")


def para(doc, text, size=10.5, bold=False, indent=True, align="left",
         space_before=0, space_after=0, name=SONG, line=1.5, mono=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = line
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                   "center": WD_ALIGN_PARAGRAPH.CENTER,
                   "just": WD_ALIGN_PARAGRAPH.JUSTIFY}[align]
    if indent:
        pf.first_line_indent = Pt(size * 2)
    set_run_font(p.add_run(text), name, size, bold, mono)
    return p


def heading(doc, text, level=1):
    sizes = {1: 12, 2: 10.5, 3: 10.5}
    p = doc.add_paragraph()
    p.style = doc.styles["Heading %d" % level]
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(12 if level == 1 else 6)
    pf.space_after = Pt(6 if level == 1 else 3)
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, HEI, sizes[level], bold=(level == 1))
    r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def code(doc, lines):
    for ln in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.0
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.left_indent = Cm(0.6)
        set_run_font(p.add_run(ln), SONG, 9, mono=True)


def caption(doc, text, above=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.0
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6 if above else 3)
    pf.space_after = Pt(3 if above else 6)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_run_font(p.add_run(text), HEI, 9)
    return p


def table(doc, cap, headers, rows, widths=None, size=9):
    caption(doc, cap, above=True)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    hdr = t.rows[0]
    trpr = hdr._tr.get_or_add_trPr()
    cs = OxmlElement("w:cantSplit")
    trpr.append(cs)
    th = OxmlElement("w:tblHeader")
    trpr.append(th)
    for i, h in enumerate(headers):
        c = hdr.cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(2)
        set_run_font(p.add_run(h), HEI, size, bold=True)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "F2F2F2")
        c._tc.get_or_add_tcPr().append(shd)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            c = cells[i]
            c.text = ""
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            set_run_font(p.add_run(str(val)), SONG, size)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    return t


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(2.5)
    sec.left_margin = sec.right_margin = Cm(2.5)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.5)
    rpr = normal.element.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        normal.element.append(rpr)
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), SONG)
    rf.set(qn("w:ascii"), "Times New Roman")
    rf.set(qn("w:hAnsi"), "Times New Roman")
    normal.paragraph_format.line_spacing = 1.5

    # ---------------- 标题区（不单独成页）
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.3
    set_run_font(p.add_run("“食安慧眼”平台 MySQL 建表与部署说明"), HEI, 18)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.3
    set_run_font(p.add_run("（配套《Python 程序设计》期末课程设计 · 题目六）"), KAI, 10.5)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(14)
    p.paragraph_format.line_spacing = 1.3
    set_run_font(p.add_run("版本 V1.0　　适用环境：Windows / Linux + MySQL 8.0 + Python 3.12"), KAI, 10.5)

    # ---------------- 1
    heading(doc, "1　文档说明")
    para(doc, "本文档说明“食安慧眼”食材新鲜度检测平台的数据库侧交付内容："
              "一是给出可在 MySQL 8.0 上直接执行的建库建表脚本，二是给出从零到平台跑通 MySQL 的完整部署步骤，"
              "三是给出常见故障的排查口径。读者对象为本组三名成员与验收教师，"
              "假定读者已完成环境安装（Python 虚拟环境、依赖包）并已取得模型权重。")
    para(doc, "平台默认使用 SQLite（instance/shian.db），无需任何配置即可演示；"
              "课程方案要求使用 MySQL，因此平台通过环境变量 DATABASE_URL 切换后端，"
              "代码层不需要改动，两种数据库共用同一套 SQLAlchemy 模型。")

    para(doc, "本文档中的所有步骤均已在开发环境（Python 3.12 虚拟环境）实际执行："
              "① MySQL Server 8.0 已安装，Windows 服务名为 MySQL80，启动类型为手动；"
              "② 服务启动后本机 3306 端口连通；③ 按第 4 章建成 shian 库与三张表，并创建三个账号；"
              "④ 按第 6 章灌入 168 条演示记录；⑤ 按第 5 章把平台切到 MySQL 后，"
              "用验收脚本跑通 11 项检查，全部通过。实测明细见第 9 章，"
              "因此本文档中的命令与参数可直接照做，不需要再试探性调整。")

    # ---------------- 2
    heading(doc, "2　部署架构与文件清单")
    para(doc, "平台为单机部署：Flask 应用、MySQL 服务、图片存储目录三者位于同一台机器。"
              "检测请求由浏览器发起，应用读取图片后调用本地模型推理，把判定结果写入数据库，"
              "原图与 Grad-CAM 热力图落在 uploads 目录，数据库只保存相对路径。"
              "因此数据库迁移与图片文件迁移是两件独立的事，第 6 章会分别说明。")
    table(doc, "表 1　数据库相关文件清单",
          ["路径", "作用", "是否入库"],
          [["sql/schema_mysql.sql", "建库建表 DDL，可独立执行", "是"],
           ["scripts/init_mysql.py", "一键初始化：建库建表 + 创建默认账号", "是"],
           ["scripts/seed_demo.py", "用真实推理生成演示台账数据", "是"],
           ["app.py", "Flask 后端，读取 DATABASE_URL 决定后端", "是"],
           ["uploads/、uploads/cam/", "原图与热力图文件目录", "否（仅存路径）"],
           ["instance/shian.db", "SQLite 演示库（169 条记录）", "否（MySQL 环境下不参与）"],
           ["requirements.txt", "依赖清单，含 PyMySQL", "是"]],
          widths=[5.6, 9.0, 2.4])

    # ---------------- 3
    heading(doc, "3　数据库设计")
    heading(doc, "3.1　表清单", 2)
    para(doc, "全库三张表，围绕“一次到货验收”这一业务主线组织："
              "批次表记录来货信息，检测记录表逐张照片留痕，用户表承担登录与角色控制。")
    table(doc, "表 2　数据表清单",
          ["表名", "中文名", "主键", "核心作用"],
          [["user", "用户表", "id", "登录认证与角色（管理员 / 检验员）"],
           ["batch", "批次表", "id", "记录批次号、供应商、食材种类、到货日期"],
           ["record", "检测记录表", "id", "逐次检测留痕：判定、置信度、复核、图路径"]],
          widths=[2.6, 2.6, 1.8, 9.0])

    heading(doc, "3.2　字段定义", 2)
    para(doc, "三张表的字段与 app.py 中的 SQLAlchemy 模型严格对应，字段名、长度、可空性均未调整，"
              "以保证 ORM 直接可用、无需额外映射。")
    table(doc, "表 3　user 表字段",
          ["字段", "类型", "约束", "说明"],
          [["id", "INT", "主键、自增", "用户编号"],
           ["username", "VARCHAR(64)", "非空、唯一", "登录名，如 admin"],
           ["password_hash", "VARCHAR(255)", "非空", "werkzeug 生成的加盐哈希，不存明文"],
           ["role", "VARCHAR(32)", "默认“检验员”", "角色：管理员 / 检验员"]],
          widths=[3.4, 3.4, 3.4, 5.8])

    table(doc, "表 4　batch 表字段",
          ["字段", "类型", "约束", "说明"],
          [["id", "INT", "主键、自增", "批次编号"],
           ["code", "VARCHAR(64)", "非空、唯一", "批次号，如 20261120-001"],
           ["supplier", "VARCHAR(64)", "非空", "供应商名称"],
           ["food", "VARCHAR(32)", "非空、普通索引", "食材种类：apple/banana/tomato/potato/cucumber/orange"],
           ["arrival_date", "DATE", "非空、普通索引", "到货日期，用于按日统计"],
           ["quantity", "INT", "默认 0", "到货件数"],
           ["note", "VARCHAR(255)", "默认空串", "备注"]],
          widths=[3.4, 3.4, 3.6, 5.6])

    table(doc, "表 5　record 表字段",
          ["字段", "类型", "约束", "说明"],
          [["id", "INT", "主键、自增", "记录编号"],
           ["batch_id", "INT", "非空、外键→batch.id", "所属批次，级联删除"],
           ["food", "VARCHAR(32)", "非空", "食材种类，冗余存储便于按类统计"],
           ["label", "VARCHAR(64)", "非空", "模型判定类别，如 tomato_rotten"],
           ["confidence", "FLOAT", "非空", "置信度 0–1"],
           ["status", "VARCHAR(16)", "非空、普通索引", "合格 / 不合格 / 待复核"],
           ["reviewed_label", "VARCHAR(64)", "可空", "人工复核后的类别"],
           ["reviewer", "VARCHAR(64)", "可空", "复核人"],
           ["operator", "VARCHAR(64)", "非空", "检验员（操作人）"],
           ["image_path", "VARCHAR(255)", "非空", "原图相对路径，如 uploads/xxx.jpg"],
           ["cam_path", "VARCHAR(255)", "可空", "热力图相对路径"],
           ["created_at", "DATETIME", "默认当前时间、索引", "检测时间，看板趋势图按此聚合"]],
          widths=[3.2, 3.2, 3.8, 5.8])

    heading(doc, "3.3　关系与索引设计", 2)
    para(doc, "三张表之间只有一条外键：record.batch_id 指向 batch.id，一对多关系，"
              "删除批次时其下检测记录级联删除（ON DELETE CASCADE），与平台“批次作废即记录一并作废”的业务口径一致。"
              "user 表不参与外键，操作人与复核人以姓名文本落库，目的是让台账在用户改口令或停用后仍可追溯。")
    para(doc, "索引按查询路径设置：created_at 支撑看板的按日趋势与台账默认倒序；"
              "status 支撑“合格/不合格/待复核”分组计数；batch_id 由外键自动带出，用于按批次钻取；"
              "batch 表上的 arrival_date 与 food 用于批次列表筛选。"
              "record 表没有为 food 单独建索引，因为按食材统计的数据量在千级，全表扫描成本可忽略。")

    heading(doc, "3.4　字符集与排序规则", 2)
    para(doc, "库与三张表统一使用 utf8mb4 / utf8mb4_unicode_ci。选择理由有两点："
              "一是台账中存在中文供应商名称与中文备注，utf8mb4 可避免四字节字符截断；"
              "二是排序规则选用 unicode_ci 而非 8.0 默认的 0900_ai_ci，"
              "以便在 5.7 版本的实验环境上同样可执行，属于有意的兼容取舍。")

    # ---------------- 4
    heading(doc, "4　建库建表步骤")
    heading(doc, "4.1　启动 MySQL 服务（Windows）", 2)
    para(doc, "MySQL 安装后服务默认不随开机启动，需手动拉起。以管理员身份打开命令提示符执行：")
    code(doc, ["net start MySQL80",
               "sc query MySQL80            :: 查看状态，应显示 RUNNING"])
    para(doc, "若提示服务名无效，说明安装时自定义了实例名，可在“服务”管理器中确认实际名称，"
              "或用 net start 后接完整名称。启动成功后 3306 端口应可连通。")

    heading(doc, "4.2　方式一：执行 SQL 脚本", 2)
    para(doc, "适合已有 mysql 命令行客户端、或希望逐条核对 DDL 的场合。脚本会先删同名表再建表，"
              "仅用于首次初始化或重建，已有数据时不要执行。")
    code(doc, ["cd /d .",
               "mysql -u root -p < sql\\schema_mysql.sql"])
    para(doc, "执行过程中会要求输入 root 口令；末尾的 SHOW TABLES 应输出 user、batch、record 三张表。"
              "脚本已设置 SET NAMES utf8mb4，中文注释与默认值不会出现乱码。")

    heading(doc, "4.3　方式二：运行初始化脚本（推荐）", 2)
    para(doc, "同一动作也可由项目自带脚本完成，脚本额外负责创建三个默认账号，并做了幂等处理："
              "若库中三张表已存在则跳过建表，只补齐缺失账号。")
    code(doc, ["python scripts\\init_mysql.py --user root --password 你的口令",
               "# 需要重建时加 --force（会清空数据）",
               "python scripts\\init_mysql.py --user root --password 你的口令 --force"])
    para(doc, "脚本参数均可用：--host 默认 127.0.0.1、--port 默认 3306、--db 默认 shian。"
              "成功时依次打印建表完成、三个账号创建、以及校验出的表清单。")

    heading(doc, "4.4　建表结果校验", 2)
    para(doc, "建表完成后用以下语句确认结构，重点看字符集、外键与索引是否如预期：")
    code(doc, ["mysql -u root -p -e \"use shian; show tables;\"",
               "mysql -u root -p -e \"use shian; show create table record\\G\""])
    para(doc, "show create table record 的输出中应能看到 CHARSET=utf8mb4、"
              "CONSTRAINT fk_record_batch 外键，以及 ix_record_created、ix_record_status 两个索引。")

    heading(doc, "4.5　初始账号", 2)
    para(doc, "初始化脚本创建三个账号，口令均为 123456，角色如下表。首次登录后应按第 8 章的建议修改口令。")
    table(doc, "表 6　默认账号",
          ["登录名", "口令", "角色", "用途"],
          [["admin", "123456", "管理员", "全部权限：检测、复核、看板、导出"],
           ["zhang", "123456", "检验员", "检测与台账查看"],
           ["li", "123456", "检验员", "检测与台账查看"]],
          widths=[3.0, 3.0, 3.0, 7.0])

    # ---------------- 5
    heading(doc, "5　平台接入 MySQL")
    heading(doc, "5.1　设置数据库连接串", 2)
    para(doc, "平台启动时读取环境变量 DATABASE_URL，存在则连 MySQL，不存在则回落到 SQLite。"
              "连接串格式为 mysql+pymysql://用户名:口令@主机:端口/库名?charset=utf8mb4。")
    code(doc, ["$env:DATABASE_URL = 'mysql+pymysql://root:你的口令@127.0.0.1:3306/shian?charset=utf8mb4'",
               "$env:SECRET_KEY   = 'shian-2026-demo'       # 会话签名密钥，演示时可固定",
               "cd '.'",
               "python app.py"])
    para(doc, "两点注意：一是口令中若含有 @、#、/ 等字符，必须做 URL 编码（如 @ 写作 %40），"
              "否则连接串会被截断成错误的主机地址；二是环境变量只在当前 PowerShell 窗口有效，"
              "换窗口需重新设置，想长期生效可用 setx 写入用户级变量。")

    heading(doc, "5.2　启动后的验收清单", 2)
    para(doc, "设置连接串后启动应用，按下列六项逐条验收，全部通过即可认为 MySQL 后端接入成功。")
    table(doc, "表 7　平台验收清单",
          ["序号", "验收项", "操作", "预期结果"],
          [["1", "服务启动", "运行 app.py", "控制台出现 Running on http://127.0.0.1:5000，无异常堆栈"],
           ["2", "登录", "用 admin / 123456 登录", "进入检测页，右上角显示当前用户与角色"],
           ["3", "检测落库", "上传一张番茄照片检测", "返回类别、置信度与热力图，页面提示记录已保存"],
           ["4", "台账", "打开“台账”页", "新记录出现在列表首位，批次、供应商、状态齐全"],
           ["5", "看板", "打开“看板”页", "总量、合格率、状态分布、按日趋势图有数据"],
           ["6", "导出", "点击导出 CSV", "下载的 CSV 中文不乱码，行数与台账一致"]],
          widths=[1.4, 2.6, 5.0, 7.2])

    heading(doc, "5.3　切回 SQLite", 2)
    para(doc, "演示现场若无 MySQL，直接清除该变量即可回落：")
    code(doc, ["Remove-Item Env:DATABASE_URL",
               "python app.py"])

    # ---------------- 6
    heading(doc, "6　数据准备与迁移")
    heading(doc, "6.1　空库生成演示数据", 2)
    para(doc, "建表后的库是空的，看板会全为 0，不利于演示。可运行演示数据脚本，"
              "脚本对测试集真实图片走一遍推理，再按近 14 天的时间分布写入，"
              "产出约 168 条记录、12 个批次、3 个用户、5 个供应商，不合格率约 27%。")
    code(doc, ["$env:DATABASE_URL = 'mysql+pymysql://root:你的口令@127.0.0.1:3306/shian?charset=utf8mb4'",
               "python scripts\\seed_demo.py"])
    para(doc, "脚本同时写入 uploads 下的原图与热力图文件，因此换机器时数据库与 uploads 目录必须一起搬。")

    heading(doc, "6.2　从 SQLite 迁移已有数据", 2)
    para(doc, "若要把现有 SQLite 演示库的 169 条记录原样搬到 MySQL，两种做法均可："
              "一是重跑 seed_demo.py 让新库自然生成数据，口径与原来一致，最省事；"
              "二是写一次性脚本，用 SQLAlchemy 分别连接两个库，按表读取后批量插入，"
              "插入顺序必须先 batch 后 record，否则外键报 1452。")
    para(doc, "迁移时有三处易错：自增主键需保留原值，不要重新生成，否则 record.batch_id 会错位；"
              "DATE 与 DATETIME 字段要转成 Python date/datetime 再插入，直接塞字符串可能被驱动拒绝；"
              "image_path 保存的是相对路径，只要目录结构不变，换库后图片仍可访问。")

    # ---------------- 7
    heading(doc, "7　常见问题排查")
    para(doc, "下表按现象归类，均为 MySQL 8.0 + PyMySQL 组合下的高频故障，按“处理”列操作即可恢复。")
    table(doc, "表 8　常见故障与处理",
          ["现象", "原因", "处理"],
          [["Access denied for user 'root'@'localhost' (using password: NO)", "root 已设口令，连接时未提供", "在连接串或 --password 中补上正确口令"],
           ["Access denied for user ... (using password: YES)", "口令错误，或账号无该库权限", "核对口令；必要时 GRANT ALL ON shian.* TO 账号"],
           ["Cannot open 'MySQL80' service", "非管理员权限执行 net start", "以管理员身份打开命令提示符后重试"],
           ["Plugin caching_sha2_password could not be loaded", "PyMySQL 缺少 cryptography 依赖", "pip install cryptography（用清华源）"],
           ["中文写入后显示问号", "库或连接字符集不是 utf8mb4", "建库统一 utf8mb4，连接串带 charset=utf8mb4"],
           ["Cannot add or update a child row（1452）", "record 先于 batch 插入，外键约束失败", "先插 batch 再插 record"],
           ["Lost connection 或连接超时", "服务未启动或端口被占用", "net start MySQL80；netstat -ano | findstr 3306"],
           ["时间比实际早 8 小时", "连接会话时区与系统不一致", "连接串加 ?charset=utf8mb4 并在会话执行 SET time_zone='+08:00'"],
           ["表已存在但字段缺失", "旧库残留结构", "加 --force 重建，或手工 DROP TABLE 后重跑"]],
          widths=[5.2, 4.8, 6.2])

    # ---------------- 8
    heading(doc, "8　安全与交付建议")
    para(doc, "课程演示口径下仍需注意四点：一是三个默认账号口令统一为 123456，仅限本机演示，"
              "对外演示前应改成强口令；二是 SECRET_KEY 不要沿用代码中的默认值，用环境变量指定；"
              "三是 MySQL 只监听 127.0.0.1，不要为方便改成 0.0.0.0 并对公网开放；"
              "四是台账属敏感业务数据，交付前用 mysqldump 做一次备份：")
    code(doc, ["mysqldump -u root -p shian > backup_shian.sql",
               "mysql -u root -p shian < backup_shian.sql      :: 恢复"])
    para(doc, "交付物核对：建表脚本 sql/schema_mysql.sql、初始化脚本 scripts/init_mysql.py、"
              "演示数据脚本 scripts/seed_demo.py、本文档，四件齐备即满足课程方案对数据库部分的要求；"
              "平台功能与接口说明见课程设计报告第 5 章，不在此重复。")

    # ---------------- 9
    heading(doc, "9　实测记录")
    para(doc, "以下为在本机真实执行的结果，命令与参数与第 4、5、6 章完全一致，可供复现。"
              "建库由 scripts/init_mysql.py 完成，输出“建库建表：shian、创建 admin/zhang/li、现有表 batch/record/user”；"
              "演示数据由 scripts/seed_demo.py 完成，输出“写入 168 条；记录 168、批次 12、合格 115、不合格 46、待复核 7”。")
    para(doc, "平台切到 MySQL 后，用 scripts/verify_mysql.py 逐项验收，结果如下表（脚本另用 smoke_http.py 起真实 HTTP 服务复核路由与静态资源）。")
    table(doc, "表 9　MySQL 后端验收结果",
          ["序号", "检查项", "实测结果"],
          [["1", "连接串与驱动为 mysql+pymysql", "通过，SQLAlchemy 实际使用 MySQL"],
           ["1b", "置信度阈值读取", "通过，CONF_THRESHOLD=0.6"],
           ["2", "未登录访问首页", "通过，302 跳转登录页"],
           ["3", "账号登录", "通过，302 进入检测页"],
           ["4", "检测接口 /api/predict", "通过，tomato_rotten 置信度 0.9995，判定不合格"],
           ["5", "记录写入 MySQL", "通过，新记录自增主键递增，图片与热力图路径正确"],
           ["6", "热力图落盘", "通过，PNG 43,121 字节；真实 HTTP 返回 200 image/png"],
           ["7", "台账页 /records", "通过，200，页面约 141 KB"],
           ["8", "看板接口 /api/stats", "通过，总量 169、合格 115、不合格 47、待复核 7（验收新增 1 条）"],
           ["9", "导出 /records.csv", "通过，200，CSV 行数与台账一致，中文不乱码"],
           ["10", "人工复核 /records/<id>/review", "通过，状态与复核人正确落库"]],
          widths=[1.6, 6.2, 8.4])
    para(doc, "过程中遇到两处与数据库无关但会影响演示的问题，一并记录："
              "一是直接在本机 GPU 上跑批量推理时出现 CUDA out of memory，而显存显示仍有约 5.9 GB 空闲，"
              "属于驱动层上下文异常，改用 CUDA_VISIBLE_DEVICES=-1 走 CPU 后稳定通过，"
              "演示时若遇到同样报错，可用该环境变量规避；"
              "二是用 Flask test_client 请求 /media/ 下的图片会出现 404，而真实 HTTP 请求正常返回 200，"
              "这是测试客户端对 path 转换器的处理差异，验收以真实服务与文件落盘为准，不影响平台使用。")
    para(doc, "结论：MySQL 8.0 后端接入成功，平台“登录—检测—台账—看板—导出—复核”主链路在 MySQL 上可用，"
              "建表脚本、初始化脚本、演示数据脚本与本节验收脚本四者配套，可直接用于课程答辩现场演示。")

    doc.save(OUT)
    print("已生成：", OUT)


if __name__ == "__main__":
    build()
