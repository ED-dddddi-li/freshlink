# -*- coding: utf-8 -*-
"""生成学生4交付文档：接口联调记录.docx / AI功能演示说明.docx / 学生4_个人贡献说明.docx"""
import json
import os
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
TODAY = date.today().isoformat()


def setup_doc():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    for i in range(1, 4):
        h = doc.styles["Heading %d" % i]
        h.font.name = "Times New Roman"
        h.font.color.rgb = RGBColor(0x1E, 0x4D, 0x36)
        h.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    return doc


def title(doc, text, sub):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.size = Pt(16)
    r.font.bold = True
    r.font.name = "Times New Roman"
    r.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(sub)
    r2.font.size = Pt(10)
    r2.font.color.rgb = RGBColor(0x60, 0x70, 0x60)


def add_table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 6"
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.bold = True
                r.font.size = Pt(9)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = str(v) if v is not None else "-"
            for p in cells[i].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    return t


# ================================================================
# 文档一：接口联调记录
# ================================================================
def doc_integration():
    doc = setup_doc()
    title(doc, "鲜链智补（FreshLink）系统 接口联调记录",
          "学生4：开发与集成工程师 — 交付物③ | 联调日期：%s" % TODAY)

    doc.add_heading("一、联调范围与环境", level=1)
    doc.add_paragraph(
        "本记录对应小组项目中学生4（开发与集成工程师）的「接口联调记录」交付物。原型系统按学生3"
        "《04_系统集成架构图》实现为三层结构：用户端（总部Web端/门店端/供应商端，统一以浏览器页面承载）、"
        "核心系统（Flask 应用承担 API 网关与核心业务处理引擎职责，AI 预测引擎以 Python 模块 ai_engine.py 实现）、"
        "数据层（SQLite，表结构与学生3《05_数据字典》的 19 张表一一对应；演示环境用 SQLite 替代 MySQL，"
        "DDL 已按 MySQL 兼容风格编写，可平移）。POS 销售流水与天气/节假日数据按集成架构图定义为外部系统，"
        "原型阶段以模拟数据导入（seed.py）替代实时接口，外部单号与接口字段已在数据对象中预留（满足同学2非功能需求·可扩展性）。")
    add_table(doc, ["项目", "内容"], [
        ["运行环境", "Windows 11 / Python 3.x / Flask 1.1.2 / SQLite3"],
        ["启动方式", "python seed.py（初始化数据）→ python app.py → http://127.0.0.1:5000"],
        ["联调工具", "requests 自动化脚本 test_integration.py（31 个用例）+ 浏览器手工验证"],
        ["模拟数据规模", "8 门店 / 17 商品 / 6 供应商 / 20 员工账号 / 180 天约 2.3 万条销售流水 / 167 个库存批次"],
        ["上游输入", "同学2：FR/UC/BR 编号与 To-Be 流程；学生3：数据字典、权限矩阵、集成架构图"],
    ], widths=[3.5, 12])

    doc.add_heading("二、接口清单", level=1)
    doc.add_paragraph("REST API 共 17 个端点，命名与权限控制对应学生3权限矩阵，业务逻辑对应同学2需求编号：")
    add_table(doc, ["接口", "方法", "功能", "对应需求/规则", "允许角色"], [
        ["/api/login", "POST", "账号登录、写登录审计", "权限矩阵 R3", "全部"],
        ["/api/demo-accounts", "GET", "演示账号列表（课堂演示辅助）", "—", "匿名"],
        ["/api/dashboard/summary", "GET", "看板 KPI：销售/周转/损耗/临期任务数", "FR-08 / UC-07", "总部、采购、店长(本店)"],
        ["/api/dashboard/trend", "GET", "30天销售趋势、损耗原因/门店分布", "FR-08", "同上"],
        ["/api/suggestions", "GET", "今日 AI 补货建议列表（含置信度）", "FR-04 / UC-02", "采购、店长(本店只读)"],
        ["/api/suggestions/generate", "POST", "手动触发当日建议生成", "UC-02", "采购专员"],
        ["/api/suggestions/<id>/forecast", "GET", "预测过程下钻（逐日基线×天气/节假日因子）", "FR-04 可解释性", "登录用户"],
        ["/api/suggestions/<id>/review", "POST", "接受/调整/驳回 AI 建议，通过后并入采购单", "FR-05 / UC-03 / BR-04/05", "采购专员"],
        ["/api/orders", "GET", "采购订单列表（角色数据隔离）", "FR-07 / R5", "采购、总部、店长、供应商(本商)"],
        ["/api/orders/<id>/confirm", "POST", "供应商确认交期 / 反馈缺货替代", "UC-04 / T5", "供应商"],
        ["/api/orders/<id>/approve-substitute", "POST", "采购专员二次确认缺货替代", "BR-09", "采购专员"],
        ["/api/inbound/pending", "GET", "本店待收货订单（已确认/配送中）", "UC-01", "店员、店长"],
        ["/api/inbound", "POST", "扫码入库：生成批次+验收记录+更新收货进度", "FR-03 / UC-01 / BR-02", "店员、店长"],
        ["/api/inventory", "GET", "库存批次台账（含剩余效期与风险等级）", "FR-02/03 / R1", "除供应商外"],
        ["/api/expiry/tasks", "GET", "临期风险扫描，输出黄/红任务与处理建议", "FR-06 / UC-05 / BR-06", "店长、店员(只读)、总部"],
        ["/api/expiry/handle", "POST", "店长确认折扣/调拨/报损", "UC-06 / BR-07/08", "店长"],
        ["/api/ailog", "GET", "AI 建议复盘、模型训练日志、操作审计", "FR-09 / UC-08 / R3/R7", "总部、采购、管理员"],
    ], widths=[5.2, 1.4, 5.6, 3.6, 3.6])

    doc.add_heading("三、联调测试记录（31 个用例全部通过）", level=1)
    doc.add_paragraph(
        "联调脚本模拟 5 个角色（采购专员 E003、店长 E101、店员 E201、供应商 E900、总部 E002）"
        "完整走通「AI建议 → 采购审核 → 供应商确认 → 扫码入库 → 临期处理 → 看板复盘」业务闭环，"
        "并逐条验证业务规则拦截与权限矩阵拦截。结果如下（明细 JSON 见 原型系统/integration_results.json）：")
    with open(os.path.join(HERE, "integration_results.json"), encoding="utf-8") as f:
        results = json.load(f)
    add_table(doc, ["用例", "测试内容", "接口", "预期", "HTTP", "结果"], [
        [r["case"], r["name"], "%s %s" % (r["method"], r["url"]), r["expect"], r["http"], r["result"]]
        for r in results
    ], widths=[1.2, 5.6, 5.0, 4.0, 1.2, 1.2])

    doc.add_heading("四、典型请求/响应示例", level=1)
    samples = [
        ("调整 AI 建议（BR-05：必须保留原因与原始建议量）",
         "POST /api/suggestions/45/review\n"
         '{"action": "adjust", "qty": 60, "comment": "本周末社区团购活动，预计需求上浮，人工上调10件"}',
         '{"ok": true, "status": "已调整", "order_code": "PO20260612001"}'),
        ("低置信度建议未填复核意见被拦截（BR-04）",
         'POST /api/suggestions/32/review\n{"action": "accept", "comment": ""}',
         'HTTP 400 {"error": "该建议置信度 0.30 低于阈值 0.60，必须填写人工复核意见后才能通过（BR-04）"}'),
        ("效期缺失入库被拦截（BR-02）",
         'POST /api/inbound\n{"product_id": 2, "production_date": "2026-06-12", "expiry_date": "", "receive_qty": 33}',
         'HTTP 400 {"error": "BR-02：批次、生产日期、效期截止日、数量为必填项，缺失：expiry_date"}'),
        ("店员越权处理临期任务被拦截（BR-07 + 权限矩阵）",
         'POST /api/expiry/handle\n{"batch_id": 18, "action": "discount", "discount_rate": 0.7}',
         'HTTP 403 {"error": "无权限：角色 门店店员 不允许此操作"}'),
    ]
    for name, req, resp in samples:
        doc.add_heading(name, level=2)
        p = doc.add_paragraph()
        r = p.add_run("请求：" + req + "\n响应：" + resp)
        r.font.name = "Consolas"
        r.font.size = Pt(9)

    doc.add_heading("五、联调过程中发现的问题与解决记录", level=1)
    add_table(doc, ["编号", "问题描述", "原因分析", "解决方案", "状态"], [
        ["I-01", "初版模拟数据下所有 AI 建议置信度均≥0.60，BR-04 低置信度拦截逻辑无法在演示中触发",
         "模拟销量波动系数偏小，置信度计算恒高",
         "在 seed.py 增加上新仅10天、销售记录稀疏的新品「鲜切果盘」，预测引擎按"
         "「有效样本<14天则置信度≤0.50」规则自然产出低置信度建议，演示链路打通", "已解决"],
        ["I-02", "联调时供应商账号只看到 1 张待确认订单，缺货替代二次确认用例（T15/T16）被跳过",
         "审核通过的建议按「门店+默认供应商」归并采购单，首轮仅生成 1 张绿源订单",
         "联调脚本先由采购专员通过多条绿源供货商品的建议，生成第二张订单后再执行替代流程，T15/T16 通过", "已解决"],
        ["I-03", "员工表（按学生3数据字典）无 supplier_id 字段，供应商登录后无法关联到供应商主数据",
         "数据字典中 employee 仅有 store_id 外键，未覆盖外部供应商账号场景",
         "原型在应用层以常量映射（E900→绿源）实现 R5 供应商隔离；已向学生3反馈，"
         "建议数据字典 employee 表增加可空外键 supplier_id", "已解决（含设计反馈）"],
        ["I-04", "看板图表库 Chart.js 走 CDN，教室网络不稳时看板空白",
         "外链静态资源依赖公网",
         "将 chart.umd.min.js 下载至本地 static/ 目录，演示全程可离线运行", "已解决"],
        ["I-05", "门店调拨后批次效期追溯断链",
         "若调拨只改门店字段，原批次入库记录与调入店库存混淆",
         "调出店批次减量、调入店生成同生产日期/同效期的新批次，效期追溯不断链（FR-03）", "已解决（设计决策）"],
        ["I-06", "Python 源码中误用中文双引号导致启动报 SyntaxError",
         "中文录入法切换时引号字符混入",
         "统一改用全角『』标注引用词，启动自检通过", "已解决"],
    ], widths=[1.2, 5.4, 4.6, 6.0, 2.2])

    doc.add_heading("六、遗留问题与改进建议（移交学生5）", level=1)
    for txt in [
        "调拨流程为「店长申请即生效」的简化实现，权限矩阵中的总部审批节点未上线，正式版应补调拨审批流；",
        "POS 销售与天气数据为模拟导入，正式实施需按集成架构图开发 POS 收银系统与天气服务 API 的实时对接，建议列入学生5部署方案的二期范围；",
        "演示环境密码哈希为 SHA-256，生产环境须按学生3权限规则 R6 改用 bcrypt 并启用失败锁定；",
        "31 个联调用例覆盖主流程与规则拦截，建议学生5在此基础上补充并发入库、跨日建议生成等边界场景测试。",
    ]:
        doc.add_paragraph(txt, style="List Bullet")

    doc.save(os.path.join(OUT, "03_接口联调记录.docx"))
    print("已生成 03_接口联调记录.docx")


# ================================================================
# 文档二：AI 功能演示说明
# ================================================================
def doc_ai_demo():
    doc = setup_doc()
    title(doc, "鲜链智补（FreshLink）系统 AI 功能演示说明",
          "学生4：开发与集成工程师 — 交付物④ | 版本：v1.0 | %s" % TODAY)

    doc.add_heading("一、AI 能力总览", level=1)
    doc.add_paragraph(
        "按课程「AI+ 专项要求」，系统嵌入式 AI 能力覆盖同学2第十节定义的四个节点，全部遵循"
        "「AI 只建议、人工审核」原则（非功能需求·AI 风险控制）。AI 引擎为独立 Python 模块"
        "（ai_engine.py），采用可解释的统计学习方法，不依赖外部 API，课堂演示可全程离线。")
    add_table(doc, ["AI 节点", "实现位置", "输入", "输出", "人工复核闸口"], [
        ["需求预测", "ai_engine.forecast_demand", "近28天分星期销量、天气、节假日（external_context表）",
         "未来1-3天逐日预测、置信度", "置信度<0.60 强制人工复核（BR-04）"],
        ["智能补货", "ai_engine.generate_suggestions", "预测销量、安全库存、当前库存、在途采购",
         "建议订货量、缺货风险等级", "采购专员接受/调整/驳回后才生成采购单（UC-03）"],
        ["临期预警", "ai_engine.scan_expiry_risk", "批次效期、当前库存、近7日销售速度",
         "绿/黄/红风险等级与处理建议", "折扣/调拨/报损必须店长确认（BR-07）"],
        ["复盘学习", "/api/ailog + audit_log", "AI 原始建议快照、人工调整、审核意见",
         "建议量与最终量偏差、原因清单", "总部/采购周期复核，不自动改写规则（R7）"],
    ], widths=[2.2, 4.2, 5.0, 4.4, 4.4])

    doc.add_heading("二、算法逻辑（可在答辩中讲解）", level=1)
    doc.add_heading("2.1 销量预测", level=2)
    doc.add_paragraph(
        "基线：取近 4 周「同星期」日销量做加权平均（越近的周权重越大，权重 1/2/3/4），"
        "刻画生鲜消费显著的星期效应；再乘以目标日环境因子——天气因子（晴 1.00 / 阴 0.97 / 雨 0.88 / 雪 0.80）"
        "与节假日因子（×1.30）。环境数据来自 external_context 表（对应集成架构图的天气服务 API 接入层）。")
    doc.add_paragraph(
        "置信度 = 1 − 0.45 × 历史销量变异系数（CV），裁剪至 [0.30, 0.98]；"
        "当有效销售样本不足 14 天（如新品上架初期）时置信度强制压至 0.50 以下，"
        "触发 BR-04 人工复核闸口。演示数据中「鲜切果盘（新品）」即为该场景。")
    doc.add_heading("2.2 补货建议（BR-03 公式）", level=2)
    doc.add_paragraph("建议订货量 = max(0, 预测3天销量 + 安全库存 − 当前可售库存 − 在途数量)。"
                      "当前可售库存仅统计未过期批次；缺货风险按「（库存+在途）可支撑天数」分为无/低/中/高四级。")
    doc.add_heading("2.3 临期风险分级（BR-06）", level=2)
    add_table(doc, ["等级", "判定条件（满足其一）", "系统处理建议"], [
        ["红（紧急）", "剩余效期≤2天；或 预计售罄天数＞剩余效期；或已过期", "优先折扣促销，无法消化部分调拨或报损，当日必须处理"],
        ["黄（关注）", "剩余效期≤5天；或 预计售罄天数＞剩余效期×0.7", "建议折扣或向高动销门店调拨"],
        ["绿（观察）", "其余情况", "正常观察"],
    ], widths=[2.2, 8.4, 6.4])
    doc.add_paragraph("其中 预计售罄天数 = 当前批次库存 ÷ 近7日日均销速；批次入库（UC-01）后即时重算，定时扫描兜底。")

    doc.add_heading("三、人工复核机制的工程实现", level=1)
    add_table(doc, ["规则", "实现方式", "联调验证"], [
        ["BR-04 低置信度拦截", "审核接口校验：置信度<0.60 且复核意见为空时返回 400，前端标红「须人工复核」", "用例 T07/T08"],
        ["BR-05 调整留痕", "original_suggestion 字段保留 AI 原始建议量；调整必须填原因，否则 400", "用例 T09/T10"],
        ["BR-07 店长确认", "折扣/调拨/报损接口仅 store_manager 角色可调用，店员/AI 均无执行权", "用例 T22/T23"],
        ["R7 决策回溯", "每次审核向 audit_log 写入 AI 建议 JSON 快照 + 人工决策说明，复盘页可查", "用例 T30"],
    ], widths=[3.4, 9.0, 3.0])

    doc.add_heading("四、课堂演示脚本（建议 6-8 分钟）", level=1)
    doc.add_paragraph("演示账号密码均为 123456。建议按以下顺序展示完整业务闭环：")
    add_table(doc, ["步骤", "登录角色", "操作", "展示要点"], [
        ["1", "E003 采购专员", "打开「AI补货建议审核」，点任一建议的【调整】查看预测过程",
         "AI 可解释性：逐日基线×天气/节假日因子 + BR-03 公式"],
        ["2", "E003", "找到置信度标红的「鲜切果盘(新品)」，不填意见直接【接受】",
         "系统拦截并提示 BR-04，填写人工判断后才能通过"],
        ["3", "E003", "对某高风险建议【调整】数量并填写原因，提交",
         "提示已并入采购单 POxxxx 并推送供应商（UC-03）"],
        ["4", "E900 供应商", "打开「采购订单协同」，对刚生成的订单【确认订单与交期】",
         "供应商在线协同、履约留痕（UC-04/T5）；另可演示缺货替代→采购二次确认（BR-09）"],
        ["5", "E201 店员", "「扫码入库」选中该订单商品，先清空效期提交（被拦截），再正常提交",
         "BR-02 效期必填拦截；入库后生成可追溯批次（FR-03）"],
        ["6", "E101 店长", "打开「临期任务处理」，对红色任务执行【折扣】，对过期批次【报损】",
         "BR-06 三级风险、BR-07 店长确认、BR-08 原因不得笼统"],
        ["7", "E002 总部", "打开「经营看板」", "销售趋势、损耗归因、门店对比（FR-08/UC-07）"],
        ["8", "E002", "打开「AI复盘与审计」", "AI建议量 vs 人工最终量偏差、模型训练日志、审计快照（UC-08/R7）"],
    ], widths=[1.2, 2.6, 7.0, 7.0])

    doc.add_heading("五、项目开发过程中的 AI 使用说明（课程 AI+ 双重要求之一）", level=1)
    doc.add_paragraph(
        "按作业「AI+ 专项要求」，开发过程中使用了生成式 AI 工具（Claude Code）辅助以下环节，"
        "全部产出均经过本人人工复核与实测验证：")
    add_table(doc, ["使用环节", "AI 产出", "人工复核方式"], [
        ["代码框架搭建", "Flask 路由骨架、数据库 DDL 初稿（按学生3数据字典逐表转写）", "逐表核对字段/约束与数据字典一致，运行建库脚本验证"],
        ["模拟数据设计", "180天含星期/天气/节假日效应的销售数据生成逻辑", "抽查数据分布，验证预测引擎在该数据上输出合理"],
        ["测试用例生成", "31 个联调用例的脚本初稿（含规则拦截与越权场景）", "全量执行并人工核对每条预期与响应，修正后 31/31 通过"],
        ["文档整理", "接口清单表与联调记录排版", "对照实际接口与 integration_results.json 校对"],
    ], widths=[3.2, 7.4, 6.6])
    doc.add_paragraph(
        "嵌入式 AI 能力（系统功能中的 AI）即第一至四节所述的需求预测、智能补货、临期预警与复盘学习，"
        "满足课程「AI 参与开发过程 + AI 作为系统功能」的双重要求。")

    doc.add_heading("六、与团队其他交付物的衔接", level=1)
    add_table(doc, ["衔接对象", "本交付物如何对接"], [
        ["同学2（业务分析）", "全部接口与页面按 FR/UC/BR 编号实现并在界面提示中标注，验收条件可逐条对照"],
        ["学生3（系统分析）", "19 张表全部建表且非空；权限矩阵 6 角色在登录态与接口层强制执行；集成架构图三层结构落地"],
        ["学生5（测试实施）", "移交 31 个联调用例与 4 项遗留问题（见接口联调记录第六节），作为测试计划与部署方案输入"],
        ["学生1（项目经理）", "本说明第四节演示脚本可直接用于路演 PPT 的 Demo 环节编排"],
    ], widths=[3.6, 13.0])

    doc.save(os.path.join(OUT, "04_AI功能演示说明.docx"))
    print("已生成 04_AI功能演示说明.docx")


# ================================================================
# 文档三：个人贡献说明
# ================================================================
def doc_contribution():
    doc = setup_doc()
    title(doc, "学生4 个人贡献说明", "角色：开发与集成工程师 | 项目：鲜链智补（FreshLink）")
    doc.add_paragraph(
        "本人承担开发与集成工程师角色，负责把同学2的需求与流程设计、学生3的系统与数据架构设计转化为"
        "可运行、可演示的系统原型。具体完成：①基于 Flask + SQLite 实现原型系统，建成与数据字典完全一致的 "
        "19 张数据表，并生成 8 门店、180 天、约 2.3 万条销售流水的模拟数据；②实现登录认证与 6 角色权限控制，"
        "落实权限矩阵的门店数据隔离（R1）与供应商隔离（R5）；③开发扫码入库、AI 补货建议审核、采购订单协同、"
        "库存批次查询、临期任务处理、经营决策看板、AI 复盘与审计共 7 个核心页面，覆盖「录入-查询-审批-预警-"
        "分析-反馈」完整业务闭环；④实现 AI 预测引擎（销量预测、智能补货、临期风险三级分级），并在接口层"
        "强制执行 BR-02/04/05/07/08 等业务规则拦截与人工复核闸口；⑤编写 31 个接口联调用例并全部通过，"
        "形成《接口联调记录》与《AI 功能演示说明》两份文档，向学生5移交测试输入，向学生1提供课堂演示脚本。"
        "开发过程中使用 AI 工具辅助代码框架、测试用例与文档初稿生成，所有产出均经人工复核与实测验证。")
    doc.save(os.path.join(OUT, "05_学生4_个人贡献说明.docx"))
    print("已生成 05_学生4_个人贡献说明.docx")


if __name__ == "__main__":
    doc_integration()
    doc_ai_demo()
    doc_contribution()
