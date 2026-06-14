# -*- coding: utf-8 -*-
"""
鲜链智补（FreshLink）- AI 预测引擎
学生4：开发与集成工程师

对应同学2需求：FR-04（AI需求预测与补货建议）、FR-06（临期与损耗预警）、FR-09（AI使用与人工复核日志）
算法约束遵循业务规则：
  BR-03 建议订货量 = 预测销量 + 安全库存 - 当前可售库存 - 在途数量，考虑起订量与冷柜容量
  BR-04 置信度低于阈值（0.60）不得一键生成采购单
  BR-06 临期风险按剩余保质期、当前库存、近7日销售速度综合判断，分绿/黄/红三级

原型采用可解释的统计学习方法（加权移动平均 + 星期/天气/节假日因子），
不依赖外部 API，所有输出均可在课堂上溯源讲解。
"""
import math
import json
from datetime import date, datetime, timedelta

CONFIDENCE_THRESHOLD = 0.60   # BR-04：低于该置信度必须人工复核
HISTORY_DAYS = 28             # 预测取近4周同星期数据
VELOCITY_DAYS = 7             # 临期风险用近7日销售速度

# 天气对生鲜客流的影响因子（基于行业经验设定，演示用）
WEATHER_FACTOR = {"晴": 1.00, "阴": 0.97, "雨": 0.88, "雪": 0.80}
HOLIDAY_FACTOR = 1.30         # 节假日需求上浮
PROMO_FACTOR = 1.20           # 促销期间需求上浮


def _daily_sales(conn, store_id, product_id, days):
    """取近 days 天的日销量序列（含没有销量的日期补0）"""
    end = date.today()
    start = end - timedelta(days=days)
    rows = conn.execute(
        "SELECT date(sale_time) AS d, SUM(sale_qty) AS qty FROM sales_transaction"
        " WHERE store_id=? AND product_id=? AND date(sale_time) >= ? AND date(sale_time) < ?"
        " GROUP BY date(sale_time)",
        (store_id, product_id, start.isoformat(), end.isoformat())).fetchall()
    by_day = {r["d"]: r["qty"] for r in rows}
    series = []
    for i in range(days):
        d = start + timedelta(days=i)
        series.append((d, by_day.get(d.isoformat(), 0)))
    return series


def _context_factor(conn, target_date):
    """读取 external_context（天气服务API接入层的本地缓存表）得到当日因子"""
    row = conn.execute(
        "SELECT weather_type, is_holiday FROM external_context WHERE context_date=?",
        (target_date.isoformat(),)).fetchone()
    factor = 1.0
    detail = {"weather": None, "is_holiday": 0}
    if row:
        detail["weather"] = row["weather_type"]
        detail["is_holiday"] = row["is_holiday"]
        factor *= WEATHER_FACTOR.get(row["weather_type"], 1.0)
        if row["is_holiday"]:
            factor *= HOLIDAY_FACTOR
    return factor, detail


def forecast_demand(conn, store_id, product_id, horizon=3):
    """
    预测未来 horizon 天该门店该商品的销量。
    方法：近4周同星期销量加权平均（越近权重越大）作为基线，
    再乘以目标日的天气/节假日因子；置信度由历史波动（变异系数）决定。
    返回 (各日预测明细, 合计预测量, 置信度)
    """
    series = _daily_sales(conn, store_id, product_id, HISTORY_DAYS)
    qty_list = [q for _, q in series]
    n = len(qty_list)
    mean = sum(qty_list) / n if n else 0.0

    # 置信度：历史数据越平稳越可信；样本不足或销量极低时降低置信度
    if mean <= 0.5:
        confidence = 0.30
    else:
        var = sum((q - mean) ** 2 for q in qty_list) / n
        cv = math.sqrt(var) / mean  # 变异系数
        confidence = max(0.30, min(0.98, 1.0 - 0.45 * cv))
    nonzero_days = sum(1 for q in qty_list if q > 0)
    if nonzero_days < 14:
        confidence = min(confidence, 0.50)  # 数据缺失标记低置信度（UC-02 异常分支）

    # 同星期加权基线：权重 1,2,3,4（越近越大）
    weekday_base = {}
    for wd in range(7):
        samples = [q for d, q in series if d.weekday() == wd]
        if samples:
            weights = list(range(1, len(samples) + 1))
            weekday_base[wd] = sum(w * q for w, q in zip(weights, samples)) / sum(weights)
        else:
            weekday_base[wd] = mean

    daily_forecast = []
    total = 0.0
    for i in range(1, horizon + 1):
        target = date.today() + timedelta(days=i)
        base = weekday_base[target.weekday()]
        factor, ctx = _context_factor(conn, target)
        pred = base * factor
        daily_forecast.append({
            "date": target.isoformat(),
            "base": round(base, 1),
            "weather": ctx["weather"],
            "is_holiday": ctx["is_holiday"],
            "factor": round(factor, 2),
            "predicted": round(pred, 1),
        })
        total += pred

    return daily_forecast, int(round(total)), round(confidence, 2)


def generate_suggestions(conn, suggestion_date=None):
    """
    UC-02：批量生成当日 AI 补货建议（每日凌晨定时任务/手动刷新）。
    只输出建议，不自动下单（非功能需求：AI 风险控制）。
    """
    suggestion_date = suggestion_date or date.today().isoformat()
    # 当日已有建议则不重复生成
    exist = conn.execute(
        "SELECT COUNT(*) AS c FROM replenish_suggestion WHERE suggestion_date=?",
        (suggestion_date,)).fetchone()["c"]
    if exist:
        return 0

    stores = conn.execute("SELECT store_id FROM store WHERE status=1").fetchall()
    products = conn.execute(
        "SELECT product_id, safety_stock, default_supplier_id FROM product WHERE status=1").fetchall()
    created = 0
    for s in stores:
        for p in products:
            sid, pid = s["store_id"], p["product_id"]
            _, predicted_3d, confidence = forecast_demand(conn, sid, pid)
            current = conn.execute(
                "SELECT COALESCE(SUM(current_qty),0) AS q FROM inventory_batch"
                " WHERE store_id=? AND product_id=? AND expiry_date >= date('now','localtime')",
                (sid, pid)).fetchone()["q"]
            in_transit = conn.execute(
                "SELECT COALESCE(SUM(d.order_qty - d.received_qty),0) AS q"
                " FROM purchase_order_detail d JOIN purchase_order o ON o.order_id=d.order_id"
                " WHERE o.store_id=? AND d.product_id=? AND o.order_status BETWEEN 1 AND 4",
                (sid, pid)).fetchone()["q"]
            safety = p["safety_stock"]
            # BR-03 核心公式
            suggested = max(0, predicted_3d + safety - current - in_transit)

            # 缺货风险等级：0无 1低 2中 3高
            available_days = (current + in_transit) / (predicted_3d / 3.0) if predicted_3d > 0 else 99
            if available_days >= 3:
                risk = 0
            elif available_days >= 2:
                risk = 1
            elif available_days >= 1:
                risk = 2
            else:
                risk = 3

            if suggested == 0 and risk == 0:
                continue  # 库存充足不生成建议，减少审核噪音
            conn.execute(
                "INSERT INTO replenish_suggestion(store_id, product_id, suggestion_date,"
                " predicted_sales_3d, current_stock, in_transit_qty, suggested_order_qty,"
                " model_confidence, shortage_risk, review_status, original_suggestion)"
                " VALUES (?,?,?,?,?,?,?,?,?,0,?)",
                (sid, pid, suggestion_date, predicted_3d, current, in_transit,
                 suggested, confidence, risk, suggested))
            created += 1
    conn.commit()
    return created


def scan_expiry_risk(conn):
    """
    UC-05：临期风险识别（库存批次更新或定时扫描触发）。
    BR-06：按剩余保质期 + 当前库存 + 近7日销售速度综合判断。
      预计售罄天数 = 当前库存 / 日均销速
      红色(2)：剩余效期 <= 2 天，或预计售罄天数 > 剩余效期
      黄色(1)：剩余效期 <= 5 天，或预计售罄天数 > 剩余效期 * 0.7
      绿色(0)：其他
    效期缺失的批次不进入自动建议（由店员补录）。
    返回风险任务列表，并把 risk_level 回写批次表。
    """
    today = date.today()
    batches = conn.execute(
        "SELECT b.*, p.product_name, p.standard_price, p.cost_price, s.store_name"
        " FROM inventory_batch b"
        " JOIN product p ON p.product_id=b.product_id"
        " JOIN store s ON s.store_id=b.store_id"
        " WHERE b.current_qty > 0").fetchall()
    tasks = []
    for b in batches:
        expiry = datetime.strptime(b["expiry_date"], "%Y-%m-%d").date()
        remaining = (expiry - today).days
        velocity_row = conn.execute(
            "SELECT COALESCE(SUM(sale_qty),0) AS q FROM sales_transaction"
            " WHERE store_id=? AND product_id=? AND sale_time >= datetime('now','localtime', ?)",
            (b["store_id"], b["product_id"], "-%d days" % VELOCITY_DAYS)).fetchone()
        velocity = velocity_row["q"] / float(VELOCITY_DAYS)
        sellout_days = (b["current_qty"] / velocity) if velocity > 0 else 999

        if remaining < 0:
            level, advice = 2, "已过期，建议立即报损并分析原因"
        elif remaining <= 2 or sellout_days > remaining:
            level = 2
            advice = "建议优先折扣促销；无法消化部分申请调拨或报损"
        elif remaining <= 5 or sellout_days > remaining * 0.7:
            level = 1
            advice = "建议折扣或向高动销门店调拨"
        else:
            level, advice = 0, "正常观察"

        conn.execute("UPDATE inventory_batch SET risk_level=? WHERE batch_id=?",
                     (level, b["batch_id"]))
        if level > 0:
            tasks.append({
                "batch_id": b["batch_id"],
                "store_id": b["store_id"],
                "store_name": b["store_name"],
                "product_id": b["product_id"],
                "product_name": b["product_name"],
                "expiry_date": b["expiry_date"],
                "remaining_days": remaining,
                "current_qty": b["current_qty"],
                "velocity": round(velocity, 1),
                "sellout_days": round(sellout_days, 1) if sellout_days < 999 else None,
                "risk_level": level,
                "advice": advice,
            })
    conn.commit()
    tasks.sort(key=lambda t: (-t["risk_level"], t["remaining_days"]))
    return tasks


def suggestion_snapshot(row):
    """生成 AI 建议快照（JSON），供 audit_log.ai_suggestion_snapshot 字段使用（R7）"""
    return json.dumps({
        "suggestion_id": row["suggestion_id"],
        "predicted_sales_3d": row["predicted_sales_3d"],
        "current_stock": row["current_stock"],
        "in_transit_qty": row["in_transit_qty"],
        "original_suggestion": row["original_suggestion"],
        "model_confidence": row["model_confidence"],
        "shortage_risk": row["shortage_risk"],
    }, ensure_ascii=False)
