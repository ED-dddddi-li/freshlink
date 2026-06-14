# -*- coding: utf-8 -*-
"""
鲜链智补（FreshLink）社区生鲜连锁门店 AI 智能补货与临期损耗管理系统 - 原型
学生4：开发与集成工程师

启动：python app.py   访问：http://127.0.0.1:5000
演示账号（密码均为 123456）：
  E001 超级管理员 | E002 总部运营 | E003 采购专员
  E101 店长1号（梅川路店）| E201 店员1号（梅川路店）| E900 供应商（绿源）

权限控制遵循学生3《06_权限矩阵.docx》：
  R1 门店角色仅看本店数据  R2 AI建议不可自动执行  R3 关键操作写审计日志
  R5 供应商仅看自己的采购单  R7 修改AI建议保留快照与原因
"""
import hashlib
import json
import math
import os
from datetime import date, timedelta
from functools import wraps

from flask import (Flask, jsonify, redirect, render_template, request,
                   session, url_for)

import ai_engine
from db import get_conn, write_audit, DB_PATH

app = Flask(__name__)
# 生产环境通过环境变量注入随机密钥；本地无环境变量时回落到演示值
app.secret_key = os.environ.get("SECRET_KEY", "freshlink-demo-secret")


def ensure_db():
    """云部署冷启动时若数据库不存在或为空，自动建表并灌入演示数据。"""
    need_seed = not os.path.exists(DB_PATH)
    if not need_seed:
        try:
            conn = get_conn()
            n = conn.execute("SELECT COUNT(*) FROM store").fetchone()[0]
            conn.close()
            need_seed = (n == 0)
        except Exception:
            need_seed = True
    if need_seed:
        import seed
        seed.seed()


ensure_db()

# 供应商账号 -> 供应商主数据映射（原型简化：员工表无 supplier_id 字段）
SUPPLIER_ACCOUNT_MAP = {"E900": 1}

ORDER_STATUS = {0: "草稿", 1: "待供应商确认", 2: "供应商已确认", 3: "配送中",
                4: "部分到货", 5: "缺货替代待确认", 6: "已取消", 7: "已完成"}
REVIEW_STATUS = {0: "待审核", 1: "已接受", 2: "已调整", 3: "已驳回"}
RISK_NAME = {0: "绿", 1: "黄", 2: "红"}


# ---------------- 认证与权限 ----------------

def current_user():
    return session.get("user")


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify({"error": "未登录"}), 401
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return wrapper


def roles_required(*role_codes):
    """权限矩阵执行点：仅允许指定角色访问"""
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            u = current_user()
            if not u:
                return jsonify({"error": "未登录"}), 401
            if u["role_code"] not in role_codes:
                return jsonify({"error": "无权限：角色 %s 不允许此操作" % u["role_name"]}), 403
            return f(*args, **kwargs)
        return wrapper
    return deco


def store_filter_sql(u, alias=""):
    """R1 数据隔离：门店角色仅看本店数据，返回 (sql片段, 参数)"""
    prefix = alias + "." if alias else ""
    if u["role_code"] in ("store_manager", "store_clerk") and u["store_id"]:
        return " AND %sstore_id = ? " % prefix, [u["store_id"]]
    return "", []


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    emp_code = data.get("emp_code", "").strip()
    password = data.get("password", "")
    conn = get_conn()
    row = conn.execute(
        "SELECT e.*, r.role_code, r.role_name, s.store_name FROM employee e"
        " JOIN role r ON r.role_id=e.role_id"
        " LEFT JOIN store s ON s.store_id=e.store_id"
        " WHERE e.emp_code=? AND e.status=1", (emp_code,)).fetchone()
    if not row:
        return jsonify({"error": "账号不存在或已停用"}), 401
    expect = "sha256$" + hashlib.sha256(password.encode("utf-8")).hexdigest()
    if row["password_hash"] != expect:
        return jsonify({"error": "密码错误"}), 401
    session["user"] = {
        "emp_id": row["emp_id"], "emp_code": row["emp_code"], "emp_name": row["emp_name"],
        "role_code": row["role_code"], "role_name": row["role_name"],
        "store_id": row["store_id"], "store_name": row["store_name"],
        "supplier_id": SUPPLIER_ACCOUNT_MAP.get(row["emp_code"]),
    }
    write_audit(conn, row["emp_id"], "LOGIN", "employee", row["emp_id"])
    conn.commit()
    return jsonify({"ok": True, "user": session["user"]})


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


# ---------------- 页面路由 ----------------

PAGES = [
    # (路径, 端点, 标题, 允许角色)
    ("/", "page_home", "经营看板", ("super_admin", "headquarters_manager", "purchaser", "store_manager")),
    ("/suggestions", "page_suggestions", "AI补货建议审核", ("purchaser", "super_admin")),
    ("/orders", "page_orders", "采购订单协同", ("purchaser", "headquarters_manager", "supplier", "super_admin")),
    ("/inbound", "page_inbound", "扫码入库", ("store_clerk", "store_manager")),
    ("/inventory", "page_inventory", "库存批次查询", ("super_admin", "headquarters_manager", "purchaser", "store_manager", "store_clerk")),
    ("/expiry", "page_expiry", "临期任务处理", ("store_manager", "store_clerk", "headquarters_manager", "super_admin")),
    ("/ailog", "page_ailog", "AI复盘与审计", ("super_admin", "headquarters_manager", "purchaser")),
]


def nav_items(u):
    return [{"path": p, "title": t} for p, _e, t, roles in PAGES if u["role_code"] in roles]


def render_page(template, title):
    u = current_user()
    return render_template(template, user=u, nav=nav_items(u), title=title)


@app.route("/")
@login_required
def page_home():
    u = current_user()
    # 店员/供应商没有看板权限，落到各自工作页
    if u["role_code"] == "store_clerk":
        return redirect(url_for("page_inbound"))
    if u["role_code"] == "supplier":
        return redirect(url_for("page_orders"))
    return render_page("dashboard.html", "经营决策看板")


@app.route("/suggestions")
@login_required
def page_suggestions():
    return render_page("suggestions.html", "AI 补货建议审核")


@app.route("/orders")
@login_required
def page_orders():
    return render_page("orders.html", "采购订单协同")


@app.route("/inbound")
@login_required
def page_inbound():
    return render_page("inbound.html", "扫码入库")


@app.route("/inventory")
@login_required
def page_inventory():
    return render_page("inventory.html", "库存批次查询")


@app.route("/expiry")
@login_required
def page_expiry():
    return render_page("expiry.html", "临期任务处理")


@app.route("/ailog")
@login_required
def page_ailog():
    return render_page("ailog.html", "AI 复盘与审计日志")


# ---------------- API：经营看板（FR-08 / UC-07）----------------

@app.route("/api/dashboard/summary")
@login_required
def api_dashboard_summary():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u)
    sales = conn.execute(
        "SELECT COALESCE(SUM(total_amount),0) AS amt, COALESCE(SUM(sale_qty),0) AS qty"
        " FROM sales_transaction WHERE date(sale_time)=date('now','localtime','-1 day')" + sf, sp).fetchone()
    loss30 = conn.execute(
        "SELECT COALESCE(SUM(loss_amount),0) AS amt FROM loss_record"
        " WHERE loss_date >= date('now','localtime','-30 days')" + sf, sp).fetchone()
    pending = conn.execute(
        "SELECT COUNT(*) AS c FROM replenish_suggestion WHERE review_status=0" + sf, sp).fetchone()
    risk = conn.execute(
        "SELECT SUM(CASE WHEN risk_level=2 THEN 1 ELSE 0 END) AS red,"
        " SUM(CASE WHEN risk_level=1 THEN 1 ELSE 0 END) AS yellow"
        " FROM inventory_batch WHERE current_qty>0" + sf, sp).fetchone()
    # 库存周转天数 ≈ 当前库存件数 / 近7日日均销量
    stock = conn.execute(
        "SELECT COALESCE(SUM(current_qty),0) AS q FROM inventory_batch WHERE 1=1" + sf, sp).fetchone()
    v7 = conn.execute(
        "SELECT COALESCE(SUM(sale_qty),0)/7.0 AS v FROM sales_transaction"
        " WHERE sale_time >= datetime('now','localtime','-7 days')" + sf, sp).fetchone()
    turnover = round(stock["q"] / v7["v"], 1) if v7["v"] else None
    return jsonify({
        "yesterday_sales": round(sales["amt"], 2), "yesterday_qty": sales["qty"],
        "loss_30d": round(loss30["amt"], 2), "pending_suggestions": pending["c"],
        "red_tasks": risk["red"] or 0, "yellow_tasks": risk["yellow"] or 0,
        "turnover_days": turnover,
    })


@app.route("/api/dashboard/trend")
@login_required
def api_dashboard_trend():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u)
    rows = conn.execute(
        "SELECT date(sale_time) AS d, ROUND(SUM(total_amount),2) AS amt"
        " FROM sales_transaction WHERE sale_time >= datetime('now','localtime','-30 days')" + sf +
        " GROUP BY date(sale_time) ORDER BY d", sp).fetchall()
    loss = conn.execute(
        "SELECT loss_category, ROUND(SUM(loss_amount),2) AS amt FROM loss_record"
        " WHERE loss_date >= date('now','localtime','-90 days')" + sf + " GROUP BY loss_category", sp).fetchall()
    cat_name = {0: "过期", 1: "变质", 2: "破损", 3: "失窃", 4: "其他", 5: "其他"}
    by_store = conn.execute(
        "SELECT s.store_name AS name, ROUND(SUM(l.loss_amount),2) AS amt FROM loss_record l"
        " JOIN store s ON s.store_id=l.store_id WHERE l.loss_date >= date('now','localtime','-90 days')"
        + sf.replace("store_id", "l.store_id") + " GROUP BY l.store_id", sp).fetchall()
    return jsonify({
        "sales_trend": [{"date": r["d"], "amount": r["amt"]} for r in rows],
        "loss_by_category": [{"name": cat_name.get(r["loss_category"], "其他"), "amount": r["amt"]} for r in loss],
        "loss_by_store": [{"name": r["name"], "amount": r["amt"]} for r in by_store],
    })


# ---- 图表A：近7天品类销售趋势 ----
@app.route("/api/dashboard/category-trend")
@login_required
def api_category_trend():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u)
    rows = conn.execute(
        "SELECT cds.report_date, c.category_name,"
        " ROUND(SUM(cds.sales_amount),2) AS amt"
        " FROM category_daily_sales cds"
        " JOIN category c ON c.category_id=cds.category_id"
        " WHERE cds.report_date >= date('now','localtime','-7 days')" +
        sf.replace("store_id", "cds.store_id") +
        " GROUP BY cds.report_date, cds.category_id"
        " ORDER BY cds.report_date, cds.category_id", sp).fetchall()
    from collections import defaultdict
    dates, by_cat = [], defaultdict(dict)
    seen_dates = []
    for r in rows:
        if r["report_date"] not in seen_dates:
            seen_dates.append(r["report_date"])
        by_cat[r["category_name"]][r["report_date"]] = r["amt"]
    datasets = []
    colors = ["#2e7d4f", "#5bbf82", "#d68910", "#2471a3", "#7d3c98"]
    for i, (cat, data) in enumerate(by_cat.items()):
        datasets.append({
            "label": cat,
            "color": colors[i % len(colors)],
            "data": [data.get(d, 0) for d in seen_dates],
        })
    return jsonify({"dates": seen_dates, "datasets": datasets})


# ---- 图表B：各店库存周转天数对比 ----
@app.route("/api/dashboard/inventory-snapshot")
@login_required
def api_inventory_snapshot():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u, "sn")
    rows = conn.execute(
        "SELECT s.store_name, ROUND(AVG(sn.avg_inventory_days),1) AS avg_days,"
        " ROUND(AVG(sn.stockout_rate),1) AS avg_stockout,"
        " ROUND(AVG(sn.near_expiry_rate),1) AS avg_near_expiry"
        " FROM inventory_snapshot sn"
        " JOIN store s ON s.store_id=sn.store_id"
        " WHERE sn.snapshot_time >= date('now','localtime','-7 days')" + sf +
        " GROUP BY sn.store_id ORDER BY avg_days", sp).fetchall()
    return jsonify({"items": [
        {"store": r["store_name"].replace("星禾鲜品·", ""),
         "avg_days": r["avg_days"],
         "stockout_rate": r["avg_stockout"],
         "near_expiry_rate": r["avg_near_expiry"]}
        for r in rows
    ]})


# ---- 图表C：异常预警 Timeline ----
@app.route("/api/dashboard/alerts")
@login_required
def api_alerts():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u, "ae")
    rows = conn.execute(
        "SELECT ae.alert_id, s.store_name, ae.alert_type, ae.alert_level,"
        " ae.alert_title, ae.is_resolved, ae.created_at"
        " FROM alert_event ae JOIN store s ON s.store_id=ae.store_id"
        " WHERE 1=1" + sf +
        " ORDER BY ae.created_at DESC LIMIT 15", sp).fetchall()
    level_name = {0: "提示", 1: "警告", 2: "严重"}
    return jsonify({"items": [
        {"id": r["alert_id"],
         "store": r["store_name"].replace("星禾鲜品·", ""),
         "type": r["alert_type"],
         "level": r["alert_level"],
         "level_name": level_name[r["alert_level"]],
         "title": r["alert_title"],
         "resolved": bool(r["is_resolved"]),
         "created_at": r["created_at"]}
        for r in rows
    ]})


# ---------------- API：AI 补货建议（FR-04/05、UC-02/03）----------------

@app.route("/api/suggestions")
@login_required
def api_suggestions():
    u = current_user()
    conn = get_conn()
    sf, sp = store_filter_sql(u, "rs")
    rows = conn.execute(
        "SELECT rs.*, s.store_name, p.product_name, p.specification, p.unit,"
        " p.safety_stock, sup.company_name AS supplier_name"
        " FROM replenish_suggestion rs"
        " JOIN store s ON s.store_id=rs.store_id"
        " JOIN product p ON p.product_id=rs.product_id"
        " LEFT JOIN supplier sup ON sup.supplier_id=p.default_supplier_id"
        " WHERE rs.suggestion_date = date('now','localtime')" + sf +
        " ORDER BY rs.review_status, rs.shortage_risk DESC, rs.model_confidence", sp).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["review_status_name"] = REVIEW_STATUS[r["review_status"]]
        d["need_manual"] = r["model_confidence"] < ai_engine.CONFIDENCE_THRESHOLD
        out.append(d)
    return jsonify({"threshold": ai_engine.CONFIDENCE_THRESHOLD, "items": out})


@app.route("/api/suggestions/generate", methods=["POST"])
@roles_required("purchaser", "super_admin")
def api_suggestions_generate():
    conn = get_conn()
    n = ai_engine.generate_suggestions(conn)
    write_audit(conn, current_user()["emp_id"], "CREATE", "replenish_suggestion", 0,
                decision="手动触发AI补货建议生成，共 %d 条" % n)
    conn.commit()
    return jsonify({"created": n})


@app.route("/api/suggestions/<int:sid>/forecast")
@login_required
def api_suggestion_forecast(sid):
    """预测明细下钻：展示AI计算过程（可解释性）"""
    conn = get_conn()
    row = conn.execute("SELECT * FROM replenish_suggestion WHERE suggestion_id=?", (sid,)).fetchone()
    if not row:
        return jsonify({"error": "建议不存在"}), 404
    daily, total, conf = ai_engine.forecast_demand(conn, row["store_id"], row["product_id"])
    return jsonify({"daily": daily, "total": total, "confidence": conf,
                    "formula": "建议订货量 = 预测销量(%d) + 安全库存 - 当前库存(%d) - 在途(%d)  [BR-03]"
                               % (row["predicted_sales_3d"], row["current_stock"], row["in_transit_qty"])})


@app.route("/api/suggestions/<int:sid>/review", methods=["POST"])
@roles_required("purchaser")   # 权限矩阵：补货建议审核仅采购专员
def api_suggestion_review(sid):
    data = request.get_json(force=True)
    action = data.get("action")           # accept / adjust / reject
    comment = (data.get("comment") or "").strip()
    new_qty = data.get("qty")
    u = current_user()
    conn = get_conn()
    row = conn.execute("SELECT * FROM replenish_suggestion WHERE suggestion_id=?", (sid,)).fetchone()
    if not row:
        return jsonify({"error": "建议不存在"}), 404
    if row["review_status"] != 0:
        return jsonify({"error": "该建议已审核过"}), 400

    low_conf = row["model_confidence"] < ai_engine.CONFIDENCE_THRESHOLD
    snapshot = ai_engine.suggestion_snapshot(row)

    if action == "accept":
        if low_conf and not comment:
            # BR-04：低置信度不得一键通过，必须填写人工判断
            return jsonify({"error": "该建议置信度 %.2f 低于阈值 %.2f，必须填写人工复核意见后才能通过（BR-04）"
                            % (row["model_confidence"], ai_engine.CONFIDENCE_THRESHOLD)}), 400
        status, final_qty = 1, row["suggested_order_qty"]
    elif action == "adjust":
        if not comment:
            return jsonify({"error": "调整AI建议必须填写原因（BR-05）"}), 400
        try:
            final_qty = int(new_qty)
        except (TypeError, ValueError):
            return jsonify({"error": "请输入调整后的数量"}), 400
        if final_qty < 0:
            return jsonify({"error": "数量不能为负"}), 400
        status = 2
    elif action == "reject":
        if not comment:
            return jsonify({"error": "驳回必须填写原因"}), 400
        status, final_qty = 3, 0
    else:
        return jsonify({"error": "未知操作"}), 400

    conn.execute(
        "UPDATE replenish_suggestion SET review_status=?, reviewer_id=?, review_comment=?,"
        " suggested_order_qty=? WHERE suggestion_id=?",
        (status, u["emp_id"], comment or None, final_qty, sid))
    # R7：审计日志保留AI原始建议快照 + 人工决策
    write_audit(conn, u["emp_id"], "APPROVE" if status == 1 else ("UPDATE" if status == 2 else "REJECT"),
                "replenish_suggestion", sid, old_value=snapshot,
                new_value=json.dumps({"final_qty": final_qty}, ensure_ascii=False),
                ai_snapshot=snapshot, decision=comment or "接受AI建议")

    order_code = None
    if status in (1, 2) and final_qty > 0:
        order_code = _append_to_order(conn, row, final_qty, u)
    conn.commit()
    return jsonify({"ok": True, "status": REVIEW_STATUS[status], "order_code": order_code})


def _append_to_order(conn, sugg, qty, u):
    """UC-03：通过审核的建议并入（门店+默认供应商）的当日采购单，并推送供应商"""
    prod = conn.execute("SELECT * FROM product WHERE product_id=?", (sugg["product_id"],)).fetchone()
    supplier_id = prod["default_supplier_id"] or 1
    order = conn.execute(
        "SELECT * FROM purchase_order WHERE store_id=? AND supplier_id=?"
        " AND date(order_date)=date('now','localtime') AND order_status IN (0,1)",
        (sugg["store_id"], supplier_id)).fetchone()
    if order:
        order_id, order_code = order["order_id"], order["order_code"]
    else:
        seq = conn.execute("SELECT COUNT(*)+1 AS n FROM purchase_order"
                           " WHERE date(order_date)=date('now','localtime')").fetchone()["n"]
        order_code = "PO%s%03d" % (date.today().strftime("%Y%m%d"), seq)
        cur = conn.execute(
            "INSERT INTO purchase_order(order_code, store_id, supplier_id, order_type,"
            " order_status, created_by, expected_delivery_date)"
            " VALUES (?,?,?,1,1,?,date('now','localtime','+1 day'))",
            (order_code, sugg["store_id"], supplier_id, u["emp_id"]))
        order_id = cur.lastrowid
    conn.execute(
        "INSERT INTO purchase_order_detail(order_id, product_id, order_qty, unit_price)"
        " VALUES (?,?,?,?)", (order_id, sugg["product_id"], qty, prod["cost_price"] or 0))
    conn.execute(
        "UPDATE purchase_order SET total_amount = (SELECT SUM(order_qty*unit_price)"
        " FROM purchase_order_detail WHERE order_id=?), order_status=1 WHERE order_id=?",
        (order_id, order_id))
    return order_code


# ---------------- API：采购订单协同（FR-07、UC-04）----------------

@app.route("/api/orders")
@login_required
def api_orders():
    u = current_user()
    conn = get_conn()
    where, params = "", []
    if u["role_code"] == "supplier":
        # R5 供应商隔离
        where, params = " WHERE o.supplier_id=?", [u["supplier_id"]]
    elif u["role_code"] in ("store_manager", "store_clerk"):
        where, params = " WHERE o.store_id=?", [u["store_id"]]
    rows = conn.execute(
        "SELECT o.*, s.store_name, sup.company_name AS supplier_name,"
        " e.emp_name AS creator_name FROM purchase_order o"
        " JOIN store s ON s.store_id=o.store_id"
        " JOIN supplier sup ON sup.supplier_id=o.supplier_id"
        " JOIN employee e ON e.emp_id=o.created_by" + where +
        " ORDER BY o.order_date DESC LIMIT 50", params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["status_name"] = ORDER_STATUS.get(r["order_status"], str(r["order_status"]))
        d["details"] = [dict(x) for x in conn.execute(
            "SELECT d.*, p.product_name, p.unit, rp.product_name AS replacement_name"
            " FROM purchase_order_detail d JOIN product p ON p.product_id=d.product_id"
            " LEFT JOIN product rp ON rp.product_id=d.replacement_product_id"
            " WHERE d.order_id=?", (r["order_id"],)).fetchall()]
        out.append(d)
    return jsonify({"items": out})


@app.route("/api/orders/<int:oid>/confirm", methods=["POST"])
@roles_required("supplier")
def api_order_confirm(oid):
    """UC-04：供应商确认交期 / 反馈缺货替代"""
    data = request.get_json(force=True)
    action = data.get("action")  # confirm / substitute
    u = current_user()
    conn = get_conn()
    order = conn.execute("SELECT * FROM purchase_order WHERE order_id=?", (oid,)).fetchone()
    if not order or order["supplier_id"] != u["supplier_id"]:
        return jsonify({"error": "无权操作该订单（R5 供应商隔离）"}), 403
    if order["order_status"] != 1:
        return jsonify({"error": "当前状态不可确认：" + ORDER_STATUS[order["order_status"]]}), 400

    if action == "confirm":
        delivery = data.get("delivery_date") or order["expected_delivery_date"]
        conn.execute("UPDATE purchase_order SET order_status=2, expected_delivery_date=?"
                     " WHERE order_id=?", (delivery, oid))
        write_audit(conn, u["emp_id"], "APPROVE", "purchase_order", oid,
                    decision="供应商确认订单，交期 %s" % delivery)
    elif action == "substitute":
        detail_id = data.get("detail_id")
        replacement_id = data.get("replacement_product_id")
        reason = (data.get("reason") or "").strip()
        if not (detail_id and replacement_id and reason):
            return jsonify({"error": "缺货替代必须选择替代商品并填写原因"}), 400
        # BR-09：替代先挂"待采购专员确认"状态，不直接替换
        conn.execute("UPDATE purchase_order_detail SET replacement_product_id=?"
                     " WHERE detail_id=? AND order_id=?", (replacement_id, detail_id, oid))
        conn.execute("UPDATE purchase_order SET order_status=5 WHERE order_id=?", (oid,))
        write_audit(conn, u["emp_id"], "UPDATE", "purchase_order_detail", detail_id,
                    decision="供应商反馈缺货替代：%s" % reason)
    else:
        return jsonify({"error": "未知操作"}), 400
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/orders/<int:oid>/approve-substitute", methods=["POST"])
@roles_required("purchaser")
def api_order_approve_substitute(oid):
    """BR-09：缺货替代须由采购专员二次确认"""
    data = request.get_json(force=True)
    accept = bool(data.get("accept"))
    u = current_user()
    conn = get_conn()
    order = conn.execute("SELECT * FROM purchase_order WHERE order_id=?", (oid,)).fetchone()
    if not order or order["order_status"] != 5:
        return jsonify({"error": "订单不在缺货替代待确认状态"}), 400
    if accept:
        conn.execute(
            "UPDATE purchase_order_detail SET product_id=replacement_product_id,"
            " replacement_product_id=NULL WHERE order_id=? AND replacement_product_id IS NOT NULL",
            (oid,))
        conn.execute("UPDATE purchase_order SET order_status=2 WHERE order_id=?", (oid,))
        decision = "采购专员同意缺货替代"
    else:
        conn.execute("UPDATE purchase_order_detail SET replacement_product_id=NULL"
                     " WHERE order_id=?", (oid,))
        conn.execute("UPDATE purchase_order SET order_status=1 WHERE order_id=?", (oid,))
        decision = "采购专员拒绝缺货替代，退回供应商重新确认"
    write_audit(conn, u["emp_id"], "APPROVE" if accept else "REJECT",
                "purchase_order", oid, decision=decision)
    conn.commit()
    return jsonify({"ok": True})


# ---------------- API：扫码入库（FR-03、UC-01）----------------

@app.route("/api/inbound/pending")
@roles_required("store_clerk", "store_manager")
def api_inbound_pending():
    """本店待收货订单（已确认/配送中）"""
    u = current_user()
    conn = get_conn()
    rows = conn.execute(
        "SELECT o.order_id, o.order_code, o.expected_delivery_date,"
        " sup.company_name AS supplier_name FROM purchase_order o"
        " JOIN supplier sup ON sup.supplier_id=o.supplier_id"
        " WHERE o.store_id=? AND o.order_status IN (2,3,4) ORDER BY o.order_date DESC",
        (u["store_id"],)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["details"] = [dict(x) for x in conn.execute(
            "SELECT d.detail_id, d.product_id, p.product_name, p.unit, p.shelf_life_days,"
            " d.order_qty, d.received_qty FROM purchase_order_detail d"
            " JOIN product p ON p.product_id=d.product_id WHERE d.order_id=?"
            " AND d.received_qty < d.order_qty", (r["order_id"],)).fetchall()]
        if d["details"]:
            out.append(d)
    return jsonify({"items": out})


@app.route("/api/inbound", methods=["POST"])
@roles_required("store_clerk", "store_manager")
def api_inbound():
    """UC-01：扫码入库并登记批次。BR-02：效期缺失不得生成正常库存。"""
    data = request.get_json(force=True)
    u = current_user()
    required = ["product_id", "production_date", "expiry_date", "receive_qty"]
    missing = [k for k in required if not data.get(k)]
    if missing:
        return jsonify({"error": "BR-02：批次、生产日期、效期截止日、数量为必填项，缺失：%s"
                        % "、".join(missing)}), 400
    try:
        qty = int(data["receive_qty"])
        reject_qty = int(data.get("reject_qty") or 0)
    except ValueError:
        return jsonify({"error": "数量必须为整数"}), 400
    if qty < 0 or reject_qty < 0:
        return jsonify({"error": "数量不能为负"}), 400
    if data["expiry_date"] <= data["production_date"]:
        return jsonify({"error": "效期截止日必须晚于生产日期"}), 400

    conn = get_conn()
    order_id = data.get("order_id")
    detail = None
    if order_id:
        detail = conn.execute(
            "SELECT * FROM purchase_order_detail WHERE order_id=? AND product_id=?",
            (order_id, data["product_id"])).fetchone()
        if detail and detail["received_qty"] + qty > detail["order_qty"]:
            return jsonify({"error": "实收累计(%d)超过订购量(%d)，请核对" %
                            (detail["received_qty"] + qty, detail["order_qty"])}), 400

    prod = conn.execute("SELECT * FROM product WHERE product_id=?", (data["product_id"],)).fetchone()
    batch_code = "B%s-%s-%s" % (date.today().strftime("%Y%m%d"), prod["product_code"], u["store_id"])

    cur = conn.execute(
        "INSERT INTO inventory_batch(store_id, product_id, purchase_order_id, production_date,"
        " expiry_date, inbound_date, inbound_qty, current_qty, unit_cost)"
        " VALUES (?,?,?,?,?,date('now','localtime'),?,?,?)",
        (u["store_id"], data["product_id"], order_id, data["production_date"],
         data["expiry_date"], qty, qty, prod["cost_price"]))
    batch_id = cur.lastrowid
    conn.execute(
        "INSERT INTO receiving_record(order_id, store_id, received_by, receive_time, product_id,"
        " batch_code, production_date, expiry_date, receive_qty, reject_qty, reject_reason,"
        " quality_check, temperature_record) VALUES (?,?,?,datetime('now','localtime'),?,?,?,?,?,?,?,?,?)",
        (order_id or 0, u["store_id"], u["emp_id"], data["product_id"], batch_code,
         data["production_date"], data["expiry_date"], qty, reject_qty,
         data.get("reject_reason"), int(data.get("quality_check", 1)),
         data.get("temperature_record")))
    if detail:
        conn.execute("UPDATE purchase_order_detail SET received_qty=received_qty+?"
                     " WHERE detail_id=?", (qty, detail["detail_id"]))
        remain = conn.execute(
            "SELECT SUM(order_qty - received_qty) AS r FROM purchase_order_detail"
            " WHERE order_id=?", (order_id,)).fetchone()["r"]
        conn.execute("UPDATE purchase_order SET order_status=?, actual_delivery_date=date('now','localtime')"
                     " WHERE order_id=?", (7 if remain <= 0 else 4, order_id))
    write_audit(conn, u["emp_id"], "CREATE", "inventory_batch", batch_id,
                new_value=json.dumps({"batch_code": batch_code, "qty": qty,
                                      "expiry": data["expiry_date"]}, ensure_ascii=False),
                decision="扫码入库登记批次")
    # 入库后即时刷新该批次风险（UC-05 触发条件之一）
    ai_engine.scan_expiry_risk(conn)
    conn.commit()
    return jsonify({"ok": True, "batch_code": batch_code})


# ---------------- API：库存批次查询 ----------------

@app.route("/api/inventory")
@login_required
def api_inventory():
    u = current_user()
    if u["role_code"] == "supplier":
        return jsonify({"error": "供应商无库存查询权限"}), 403
    conn = get_conn()
    sf, sp = store_filter_sql(u, "b")
    rows = conn.execute(
        "SELECT b.*, s.store_name, p.product_name, p.unit, p.specification,"
        " CAST(julianday(b.expiry_date) - julianday('now','localtime') AS INT) AS remaining_days"
        " FROM inventory_batch b JOIN store s ON s.store_id=b.store_id"
        " JOIN product p ON p.product_id=b.product_id"
        " WHERE b.current_qty > 0" + sf +
        " ORDER BY b.risk_level DESC, b.expiry_date LIMIT 300", sp).fetchall()
    return jsonify({"items": [dict(r) for r in rows]})


# ---------------- API：临期任务（FR-06、UC-05/06）----------------

@app.route("/api/expiry/tasks")
@login_required
def api_expiry_tasks():
    u = current_user()
    if u["role_code"] == "supplier":
        return jsonify({"error": "无权限"}), 403
    conn = get_conn()
    tasks = ai_engine.scan_expiry_risk(conn)
    if u["role_code"] in ("store_manager", "store_clerk"):
        tasks = [t for t in tasks if t["store_id"] == u["store_id"]]
    stores = [dict(r) for r in conn.execute(
        "SELECT store_id, store_name FROM store WHERE status=1").fetchall()]
    return jsonify({"items": tasks, "stores": stores})


@app.route("/api/expiry/handle", methods=["POST"])
@roles_required("store_manager")   # BR-07：折扣/调拨/报损必须店长确认
def api_expiry_handle():
    data = request.get_json(force=True)
    action = data.get("action")        # discount / transfer / loss
    batch_id = data.get("batch_id")
    u = current_user()
    conn = get_conn()
    batch = conn.execute(
        "SELECT b.*, p.product_name, p.cost_price, p.standard_price FROM inventory_batch b"
        " JOIN product p ON p.product_id=b.product_id WHERE b.batch_id=?", (batch_id,)).fetchone()
    if not batch:
        return jsonify({"error": "批次不存在"}), 404
    if batch["store_id"] != u["store_id"]:
        return jsonify({"error": "R1 数据隔离：只能处理本店批次"}), 403
    snapshot = json.dumps({"batch_id": batch["batch_id"], "risk_level": batch["risk_level"],
                           "current_qty": batch["current_qty"],
                           "expiry_date": batch["expiry_date"]}, ensure_ascii=False)

    if action == "discount":
        try:
            rate = float(data.get("discount_rate"))
        except (TypeError, ValueError):
            return jsonify({"error": "请输入折扣率，如 0.7 表示7折"}), 400
        if not 0 < rate < 1:
            return jsonify({"error": "折扣率应在 0-1 之间"}), 400
        conn.execute(
            "INSERT INTO promotion_record(store_id, product_id, batch_id, discount_type,"
            " discount_rate, start_date, end_date, approved_by)"
            " VALUES (?,?,?,0,?,date('now','localtime'),?,?)",
            (batch["store_id"], batch["product_id"], batch_id, rate,
             batch["expiry_date"], u["emp_id"]))
        decision = "店长确认临期折扣 %.1f 折" % (rate * 10)
    elif action == "transfer":
        to_store = data.get("to_store_id")
        qty = data.get("qty")
        reason = (data.get("reason") or "").strip()
        try:
            qty = int(qty)
        except (TypeError, ValueError):
            return jsonify({"error": "请输入调拨数量"}), 400
        if not (to_store and reason):
            return jsonify({"error": "调拨必须选择调入门店并填写原因"}), 400
        if int(to_store) == u["store_id"]:
            return jsonify({"error": "调入门店不能是本店"}), 400
        if qty <= 0 or qty > batch["current_qty"]:
            return jsonify({"error": "调拨数量超出批次库存"}), 400
        conn.execute(
            "INSERT INTO transfer_record(from_store_id, to_store_id, product_id, batch_id,"
            " transfer_qty, transfer_reason, transfer_status, requested_by, approved_by)"
            " VALUES (?,?,?,?,?,?,1,?,?)",
            (u["store_id"], to_store, batch["product_id"], batch_id, qty, reason,
             u["emp_id"], u["emp_id"]))
        conn.execute("UPDATE inventory_batch SET current_qty=current_qty-? WHERE batch_id=?",
                     (qty, batch_id))
        # 调入门店生成同效期新批次
        conn.execute(
            "INSERT INTO inventory_batch(store_id, product_id, production_date, expiry_date,"
            " inbound_date, inbound_qty, current_qty, unit_cost)"
            " VALUES (?,?,?,?,date('now','localtime'),?,?,?)",
            (to_store, batch["product_id"], batch["production_date"], batch["expiry_date"],
             qty, qty, batch["unit_cost"]))
        decision = "店长确认调拨 %d 件至门店 %s：%s" % (qty, to_store, reason)
    elif action == "loss":
        qty = data.get("qty")
        category = data.get("loss_category")
        reason = (data.get("reason") or "").strip()
        try:
            qty = int(qty)
            category = int(category)
        except (TypeError, ValueError):
            return jsonify({"error": "请填写报损数量并选择原因分类"}), 400
        # BR-08：损耗必须选择原因分类，"其他"必须填写说明
        if category in (4, 5) and not reason:
            return jsonify({"error": "BR-08：原因选择『其他』时必须填写详细说明"}), 400
        if not reason:
            return jsonify({"error": "BR-08：损耗原因不得为空、不得笼统"}), 400
        if qty <= 0 or qty > batch["current_qty"]:
            return jsonify({"error": "报损数量超出批次库存"}), 400
        conn.execute(
            "INSERT INTO loss_record(batch_id, store_id, product_id, loss_date, loss_qty,"
            " loss_amount, loss_category, loss_reason, handling_method, confirmed_by)"
            " VALUES (?,?,?,date('now','localtime'),?,?,?,?,?,?)",
            (batch_id, batch["store_id"], batch["product_id"], qty,
             round(qty * (batch["unit_cost"] or batch["cost_price"] or 0), 2),
             category, reason, int(data.get("handling_method", 0)), u["emp_id"]))
        conn.execute("UPDATE inventory_batch SET current_qty=current_qty-? WHERE batch_id=?",
                     (qty, batch_id))
        decision = "店长确认报损 %d 件：%s" % (qty, reason)
    else:
        return jsonify({"error": "未知操作"}), 400

    write_audit(conn, u["emp_id"], "APPROVE", "inventory_batch", batch_id,
                ai_snapshot=snapshot, decision=decision)
    ai_engine.scan_expiry_risk(conn)
    conn.commit()
    return jsonify({"ok": True})


# ---------------- API：AI 复盘与审计（FR-09、UC-08）----------------

@app.route("/api/ailog")
@roles_required("super_admin", "headquarters_manager", "purchaser")
def api_ailog():
    conn = get_conn()
    logs = conn.execute(
        "SELECT a.*, e.emp_name FROM audit_log a JOIN employee e ON e.emp_id=a.user_id"
        " ORDER BY a.log_id DESC LIMIT 100").fetchall()
    models = conn.execute(
        "SELECT * FROM model_training_log ORDER BY training_id DESC").fetchall()
    # UC-08：建议复盘 - 已审核建议的 AI 建议量 vs 最终量
    review = conn.execute(
        "SELECT rs.suggestion_id, s.store_name, p.product_name, rs.original_suggestion,"
        " rs.suggested_order_qty, rs.model_confidence, rs.review_status, rs.review_comment,"
        " e.emp_name AS reviewer FROM replenish_suggestion rs"
        " JOIN store s ON s.store_id=rs.store_id JOIN product p ON p.product_id=rs.product_id"
        " LEFT JOIN employee e ON e.emp_id=rs.reviewer_id"
        " WHERE rs.review_status > 0 ORDER BY rs.suggestion_id DESC LIMIT 50").fetchall()
    out_review = []
    for r in review:
        d = dict(r)
        d["review_status_name"] = REVIEW_STATUS[r["review_status"]]
        d["deviation"] = (r["suggested_order_qty"] - (r["original_suggestion"] or 0))
        out_review.append(d)
    return jsonify({
        "audit": [dict(r) for r in logs],
        "models": [dict(r) for r in models],
        "reviews": out_review,
    })


@app.route("/api/demo-accounts")
def api_demo_accounts():
    return jsonify({"items": [
        {"code": "E003", "name": "李采购（采购专员）", "hint": "AI建议审核/下单"},
        {"code": "E101", "name": "店长1号（梅川路店）", "hint": "临期任务处理"},
        {"code": "E201", "name": "店员1号（梅川路店）", "hint": "扫码入库"},
        {"code": "E900", "name": "绿源供应商协同员", "hint": "订单确认/到货"},
        {"code": "E002", "name": "王运营（总部）", "hint": "经营看板"},
        {"code": "E001", "name": "system 管理员", "hint": "全部权限"},
    ]})


if __name__ == "__main__":
    # 云平台通过 PORT 环境变量指定端口；本地默认 5000
    port = int(os.environ.get("PORT", 5000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    print("鲜链智补原型系统启动：http://%s:%d  （演示密码均为 123456）" % (host, port))
    app.run(host=host, port=port, debug=False)
