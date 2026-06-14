# -*- coding: utf-8 -*-
"""
鲜链智补（FreshLink）- 模拟数据生成
学生4：开发与集成工程师

按同学2业务背景生成演示数据：星禾鲜品 8 家社区门店、5 大品类、
近 180 天销售流水（含星期、天气、节假日、促销效应），
库存批次刻意构造绿/黄/红三档临期风险供演示。
"""
import random
import hashlib
from datetime import date, timedelta

from db import get_conn, init_db, DB_PATH
import ai_engine

random.seed(42)  # 固定随机种子，保证每次重建演示数据一致

TODAY = date.today()
HISTORY_DAYS = 180


def pwd(p):
    """演示环境用 sha256（生产按学生3权限规则 R6 使用 bcrypt）"""
    return "sha256$" + hashlib.sha256(p.encode("utf-8")).hexdigest()


STORES = [
    ("SH001", "星禾鲜品·梅川路店", "梅川社区", 120, 800),
    ("SH002", "星禾鲜品·真华路店", "真华社区", 95, 600),
    ("SH003", "星禾鲜品·万里店", "万里社区", 150, 1000),
    ("SH004", "星禾鲜品·甘泉店", "甘泉社区", 80, 500),
    ("SH005", "星禾鲜品·曹杨店", "曹杨社区", 110, 700),
    ("SH006", "星禾鲜品·长寿店", "长寿社区", 130, 900),
    ("SH007", "星禾鲜品·宜川店", "宜川社区", 90, 550),
    ("SH008", "星禾鲜品·石泉店", "石泉社区", 100, 650),
]

CATEGORIES = [
    ("C01", "蔬菜水果"), ("C02", "乳品"), ("C03", "熟食"), ("C04", "冷冻食品"), ("C05", "家庭日配"),
]

SUPPLIERS = [
    ("SUP01", "绿源农产品配送有限公司", "蔬菜水果", 7, 1, 300, 96.5, 95.0),
    ("SUP02", "晨光乳业供应链有限公司", "乳品", 15, 1, 500, 98.2, 97.5),
    ("SUP03", "鲜厨食品加工有限公司", "熟食", 7, 1, 200, 93.8, 94.0),
    ("SUP04", "冰川冷链食品有限公司", "冷冻食品", 30, 2, 800, 95.0, 96.0),
    ("SUP05", "每日鲜配商贸有限公司", "家庭日配", 15, 1, 300, 97.1, 95.5),
    ("SUP06", "城郊直采蔬果合作社", "蔬菜水果", 7, 1, 200, 91.5, 92.0),
]

# (编码, 名称, 品类idx, 规格, 单位, 保质期天数, 售价, 成本, 安全库存, 供应商idx, 易腐, 日均销量基线)
PRODUCTS = [
    ("P001", "精选生菜", 0, "300g/份", "份", 4, 3.5, 2.0, 15, 0, 1, 22),
    ("P002", "本地番茄", 0, "500g/份", "份", 6, 5.0, 3.0, 20, 0, 1, 28),
    ("P003", "红富士苹果", 0, "4个/袋", "袋", 14, 12.8, 8.5, 15, 5, 1, 18),
    ("P004", "海南香蕉", 0, "500g/把", "把", 5, 6.5, 4.0, 18, 5, 1, 25),
    ("P005", "鲜牛奶", 1, "950ml/瓶", "瓶", 7, 13.9, 9.5, 25, 1, 1, 35),
    ("P006", "原味酸奶", 1, "100g*8杯", "组", 14, 16.8, 11.0, 15, 1, 1, 16),
    ("P007", "低温鲜酪乳", 1, "450ml/瓶", "瓶", 10, 9.9, 6.5, 10, 1, 1, 10),
    ("P008", "卤味烧鸡", 2, "600g/只", "只", 2, 25.8, 17.0, 8, 2, 1, 9),
    ("P009", "凉拌豆干", 2, "250g/盒", "盒", 3, 8.8, 5.5, 10, 2, 1, 12),
    ("P010", "现做寿司拼盘", 2, "8件/盒", "盒", 1, 19.9, 12.0, 6, 2, 1, 8),
    ("P011", "速冻水饺", 3, "500g/袋", "袋", 180, 15.9, 10.0, 20, 3, 0, 14),
    ("P012", "冷冻虾仁", 3, "250g/袋", "袋", 270, 29.9, 21.0, 12, 3, 0, 7),
    ("P013", "速冻汤圆", 3, "360g/袋", "袋", 180, 9.9, 6.0, 15, 3, 0, 9),
    ("P014", "鲜鸡蛋", 4, "10枚/盒", "盒", 20, 13.5, 9.0, 30, 4, 1, 32),
    ("P015", "嫩豆腐", 4, "350g/盒", "盒", 5, 3.2, 1.8, 20, 4, 1, 24),
    ("P016", "切片吐司", 4, "400g/袋", "袋", 5, 8.9, 5.0, 15, 4, 1, 17),
    # 上新约10天的新品：历史数据稀疏，用于演示 BR-04 低置信度人工复核拦截
    ("P017", "鲜切果盘（新品）", 0, "400g/盒", "盒", 2, 15.9, 9.5, 8, 0, 1, 6),
]
NEW_PRODUCT_CODES = {"P017": 10}  # 商品编码 -> 仅生成最近N天稀疏销售

WEATHERS = ["晴", "晴", "晴", "阴", "阴", "雨", "雨", "雪"]  # 加权抽样
HOLIDAYS_2026 = {  # 覆盖演示数据区间的主要节假日
    "2026-01-01": "元旦", "2026-02-16": "除夕", "2026-02-17": "春节", "2026-02-18": "春节",
    "2026-02-19": "春节", "2026-04-05": "清明节", "2026-05-01": "劳动节", "2026-05-02": "劳动节",
    "2026-05-03": "劳动节", "2026-06-19": "端午节",
}


def seed():
    import os
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()
    conn = get_conn()
    c = conn.cursor()

    # ---- 角色与员工（与学生3权限矩阵的 6 角色一致）----
    roles = [
        ("super_admin", "超级管理员", "系统运维，拥有最高权限"),
        ("headquarters_manager", "总部管理人员", "总部运营/管理岗"),
        ("purchaser", "采购专员", "负责审核AI建议并下单"),
        ("store_manager", "门店店长", "门店经营负责人"),
        ("store_clerk", "门店店员", "扫码入库、盘点、报损执行"),
        ("supplier", "供应商", "外部供应商账号"),
    ]
    c.executemany("INSERT INTO role(role_code, role_name, role_desc) VALUES (?,?,?)", roles)

    # ---- 主数据 ----
    c.executemany(
        "INSERT INTO category(category_code, category_name, sort_order) VALUES (?,?,?)",
        [(code, name, i + 1) for i, (code, name) in enumerate(CATEGORIES)])
    c.executemany(
        "INSERT INTO supplier(supplier_code, company_name, supply_category, payment_terms,"
        " delivery_cycle, min_order_amount, on_time_rate, quality_score) VALUES (?,?,?,?,?,?,?,?)",
        SUPPLIERS)
    for code, name, comm, area, fridge in STORES:
        c.execute(
            "INSERT INTO store(store_code, store_name, community, area_sqm, fridge_capacity,"
            " opening_date, status) VALUES (?,?,?,?,?,?,1)",
            (code, name, comm, area, fridge, "2023-06-01"))
    for p in PRODUCTS:
        code, name, cat, spec, unit, life, price, cost, safety, sup, perish, _base = p
        c.execute(
            "INSERT INTO product(product_code, product_name, category_id, specification, unit,"
            " shelf_life_days, standard_price, cost_price, safety_stock, default_supplier_id,"
            " is_perishable, barcode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, name, cat + 1, spec, unit, life, price, cost, safety, sup + 1,
             perish, "69%s" % code[1:].zfill(11)))

    # ---- 员工账号（演示密码统一 123456）----
    emps = [
        ("E001", "system 管理员", 1, None, "13900000001"),
        ("E002", "王运营（总部）", 2, None, "13900000002"),
        ("E003", "李采购", 3, None, "13900000003"),
    ]
    for i in range(8):
        emps.append(("E1%02d" % (i + 1), "店长%d号" % (i + 1), 4, i + 1, "138000001%02d" % i))
        emps.append(("E2%02d" % (i + 1), "店员%d号" % (i + 1), 5, i + 1, "138000002%02d" % i))
    emps.append(("E900", "绿源供应商协同员", 6, None, "13700000001"))
    for code, name, role_id, store_id, phone in emps:
        c.execute(
            "INSERT INTO employee(emp_code, emp_name, role_id, store_id, phone, password_hash)"
            " VALUES (?,?,?,?,?,?)", (code, name, role_id, store_id, phone, pwd("123456")))
    for i in range(8):  # 回填店长ID
        c.execute("UPDATE store SET manager_id=(SELECT emp_id FROM employee WHERE emp_code=?)"
                  " WHERE store_id=?", ("E1%02d" % (i + 1), i + 1))

    # ---- 外部环境表：过去180天 + 未来7天 的天气与节假日 ----
    for offset in range(-HISTORY_DAYS, 8):
        d = TODAY + timedelta(days=offset)
        weather = random.choice(WEATHERS)
        if d.month in (12, 1, 2) and weather == "雨" and random.random() < 0.3:
            weather = "雪"
        elif d.month not in (12, 1, 2) and weather == "雪":
            weather = "雨"
        hi = random.randint({1: 5, 2: 8, 3: 14, 4: 20, 5: 26, 6: 30, 7: 34, 8: 33,
                             9: 28, 10: 22, 11: 15, 12: 8}[d.month] - 2,
                            {1: 5, 2: 8, 3: 14, 4: 20, 5: 26, 6: 30, 7: 34, 8: 33,
                             9: 28, 10: 22, 11: 15, 12: 8}[d.month] + 3)
        holiday = HOLIDAYS_2026.get(d.isoformat())
        c.execute(
            "INSERT INTO external_context(context_date, weather_type, temperature_high,"
            " temperature_low, is_holiday, holiday_name) VALUES (?,?,?,?,?,?)",
            (d.isoformat(), weather, hi, hi - 7, 1 if holiday else 0, holiday))

    # ---- 销售流水：店 × 商品 × 日（按日聚合为1条流水，控制数据量）----
    ctx = {r["context_date"]: r for r in
           c.execute("SELECT * FROM external_context").fetchall()}
    weather_f = {"晴": 1.0, "阴": 0.97, "雨": 0.88, "雪": 0.80}
    store_scale = [1.0, 0.8, 1.3, 0.6, 0.9, 1.15, 0.7, 0.85]  # 门店规模差异
    sales_rows = []
    for si in range(8):
        for pi, p in enumerate(PRODUCTS):
            base = p[11] * store_scale[si]
            price = p[6]
            new_days = NEW_PRODUCT_CODES.get(p[0])
            for offset in range(-(new_days or HISTORY_DAYS), 0):
                d = TODAY + timedelta(days=offset)
                if new_days and random.random() < 0.4:
                    continue  # 新品上架初期销售记录稀疏且不连续
                row = ctx[d.isoformat()]
                f = weather_f.get(row["weather_type"], 1.0)
                if row["is_holiday"]:
                    f *= 1.3
                if d.weekday() >= 5:
                    f *= 1.15  # 周末客流上浮
                promo = random.random() < 0.06
                if promo:
                    f *= 1.2
                qty = max(0, int(random.gauss(base * f, base * 0.18)))
                if qty == 0:
                    continue
                unit_price = round(price * (0.85 if promo else 1.0), 2)
                sales_rows.append((
                    si + 1, pi + 1, d.isoformat() + " 18:00:00", qty, unit_price,
                    round(qty * unit_price, 2),
                    round(qty * (price - unit_price), 2) if promo else 0,
                    "周末促销" if promo else None,
                    row["weather_type"], row["is_holiday"]))
    c.executemany(
        "INSERT INTO sales_transaction(store_id, product_id, sale_time, sale_qty, unit_price,"
        " total_amount, discount_amount, promotion_tag, weather, is_holiday)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)", sales_rows)

    # ---- 库存批次：每店每商品 1-2 个在库批次，刻意构造三档临期风险 ----
    for si in range(8):
        for pi, p in enumerate(PRODUCTS):
            life = p[5]
            base = int(p[11] * store_scale[si])
            # 正常批次：近期入库，效期较充裕
            inbound_offset = random.randint(0, max(1, life // 3))
            prod_date = TODAY - timedelta(days=inbound_offset)
            expiry = prod_date + timedelta(days=life)
            qty = max(3, int(base * random.uniform(1.2, 2.5)))
            c.execute(
                "INSERT INTO inventory_batch(store_id, product_id, production_date, expiry_date,"
                " inbound_date, inbound_qty, current_qty, unit_cost) VALUES (?,?,?,?,?,?,?,?)",
                (si + 1, pi + 1, prod_date.isoformat(), expiry.isoformat(),
                 prod_date.isoformat(), qty, qty, p[7]))
            # 30% 概率追加一个临期批次（剩余效期 0-4 天）用于预警演示
            if p[10] == 1 and random.random() < 0.30:
                remain = random.randint(0, 4)
                prod_date2 = TODAY - timedelta(days=max(1, life - remain))
                expiry2 = prod_date2 + timedelta(days=life)
                qty2 = max(2, int(base * random.uniform(0.4, 1.0)))
                c.execute(
                    "INSERT INTO inventory_batch(store_id, product_id, production_date,"
                    " expiry_date, inbound_date, inbound_qty, current_qty, unit_cost)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (si + 1, pi + 1, prod_date2.isoformat(), expiry2.isoformat(),
                     prod_date2.isoformat(), qty2, qty2, p[7]))

    # ---- 历史采购单（部分在途，供"在途数量"演示）----
    purchaser_id = c.execute("SELECT emp_id FROM employee WHERE emp_code='E003'").fetchone()[0]
    for i in range(6):
        si = random.randint(1, 8)
        sup = random.randint(1, 6)
        status = random.choice([2, 3, 7, 7])  # 2=已确认 3=配送中 7=已完成
        order_date = TODAY - timedelta(days=random.randint(1, 10))
        c.execute(
            "INSERT INTO purchase_order(order_code, store_id, supplier_id, order_type,"
            " order_status, created_by, order_date, expected_delivery_date, total_amount)"
            " VALUES (?,?,?,?,?,?,?,?,0)",
            ("PO%s%03d" % (order_date.strftime("%Y%m%d"), i + 1), si, sup, 1, status,
             purchaser_id, order_date.isoformat() + " 09:00:00",
             (order_date + timedelta(days=2)).isoformat()))
        oid = c.lastrowid
        total = 0
        for _ in range(random.randint(1, 3)):
            pi = random.randint(1, len(PRODUCTS))
            qty = random.randint(10, 60)
            received = qty if status == 7 else 0
            unit = PRODUCTS[pi - 1][7]
            c.execute(
                "INSERT INTO purchase_order_detail(order_id, product_id, order_qty,"
                " received_qty, unit_price) VALUES (?,?,?,?,?)",
                (oid, pi, qty, received, unit))
            total += qty * unit
        c.execute("UPDATE purchase_order SET total_amount=? WHERE order_id=?",
                  (round(total, 2), oid))

    # ---- 历史损耗记录（供看板损耗趋势演示）----
    reasons = [(0, "效期到期未及时折扣处理"), (1, "夏季高温叶菜失水变质"),
               (2, "顾客挑拣造成包装破损"), (1, "冷链温度异常导致变质"),
               (0, "节后销量回落剩余过期")]
    batch_ids = [r["batch_id"] for r in c.execute(
        "SELECT batch_id FROM inventory_batch").fetchall()]
    mgr_ids = [r["emp_id"] for r in c.execute(
        "SELECT emp_id FROM employee WHERE role_id=4").fetchall()]
    for i in range(40):
        bid = random.choice(batch_ids)
        b = c.execute("SELECT store_id, product_id, unit_cost FROM inventory_batch"
                      " WHERE batch_id=?", (bid,)).fetchone()
        qty = random.randint(1, 8)
        cat, reason = random.choice(reasons)
        d = TODAY - timedelta(days=random.randint(1, 90))
        c.execute(
            "INSERT INTO loss_record(batch_id, store_id, product_id, loss_date, loss_qty,"
            " loss_amount, loss_category, loss_reason, handling_method, confirmed_by)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (bid, b["store_id"], b["product_id"], d.isoformat(), qty,
             round(qty * (b["unit_cost"] or 5), 2), cat, reason, 0,
             mgr_ids[b["store_id"] - 1]))

    # ---- 门店经营日报：近30天按日聚合 ----
    c.execute("""
        INSERT INTO store_daily_report(report_date, store_id, total_sales, order_count,
            gross_profit, gross_profit_rate, stockout_count, loss_amount,
            inventory_turnover_days, near_expiry_alert_count)
        SELECT date(st.sale_time), st.store_id, ROUND(SUM(st.total_amount),2), COUNT(*),
            ROUND(SUM((st.unit_price - COALESCE(p.cost_price,0)) * st.sale_qty),2),
            ROUND(SUM((st.unit_price - COALESCE(p.cost_price,0)) * st.sale_qty)
                  * 100.0 / SUM(st.total_amount), 2),
            0,
            COALESCE((SELECT SUM(l.loss_amount) FROM loss_record l
                      WHERE l.store_id=st.store_id AND l.loss_date=date(st.sale_time)),0),
            NULL, 0
        FROM sales_transaction st JOIN product p ON p.product_id=st.product_id
        WHERE date(st.sale_time) >= date('now','localtime','-30 days')
        GROUP BY date(st.sale_time), st.store_id
    """)

    # ---- 扫描临期风险，填充 risk_level，为 alert_event 生成做准备 ----
    conn.commit()  # 先提交库存批次数据
    ai_engine.scan_expiry_risk(conn)
    conn.commit()

    # ---- 品类日销售汇总（category_daily_sales，近30天，G2图表数据源）----
    c.execute("""
        INSERT INTO category_daily_sales
            (report_date, store_id, category_id, sales_amount, sales_qty,
             sales_ratio, gross_profit, loss_amount, stockout_count)
        SELECT
            date(st.sale_time) AS report_date,
            st.store_id,
            p.category_id,
            ROUND(SUM(st.total_amount), 2),
            SUM(st.sale_qty),
            0.0,
            ROUND(SUM((st.unit_price - COALESCE(p.cost_price, 0)) * st.sale_qty), 2),
            COALESCE((
                SELECT ROUND(SUM(lr.loss_amount), 2)
                FROM loss_record lr
                WHERE lr.store_id = st.store_id
                  AND lr.loss_date = date(st.sale_time)
                  AND lr.product_id IN (
                      SELECT product_id FROM product WHERE category_id = p.category_id)
            ), 0),
            0
        FROM sales_transaction st
        JOIN product p ON p.product_id = st.product_id
        WHERE date(st.sale_time) >= date('now','localtime', '-30 days')
        GROUP BY date(st.sale_time), st.store_id, p.category_id
    """)
    # 回填 sales_ratio（品类占该店当日总销售额比例）
    c.execute("""
        UPDATE category_daily_sales
        SET sales_ratio = ROUND(
            sales_amount * 100.0 / COALESCE((
                SELECT SUM(c2.sales_amount)
                FROM category_daily_sales c2
                WHERE c2.store_id = category_daily_sales.store_id
                  AND c2.report_date = category_daily_sales.report_date
            ), 1), 2)
    """)

    # ---- 库存健康快照（inventory_snapshot，每日1条，近14天，G3/G7数据源）----
    all_products = c.execute("SELECT product_id FROM product").fetchall()
    total_sku = len(all_products)
    for si in range(8):
        for day_off in range(14, 0, -1):
            snap_day = TODAY - timedelta(days=day_off)
            # 截至当天的库存批次状态（用当前快照近似历史，演示用）
            batches = c.execute(
                "SELECT ib.current_qty, ib.risk_level, p.cost_price,"
                " julianday(ib.expiry_date) - julianday(?) AS rem"
                " FROM inventory_batch ib JOIN product p ON p.product_id=ib.product_id"
                " WHERE ib.store_id=?", (snap_day.isoformat(), si + 1)).fetchall()
            stockout = sum(1 for b in batches if b["current_qty"] == 0)
            near_exp = sum(1 for b in batches if 0 < b["rem"] <= 3)
            urgent = sum(1 for b in batches if 0 < b["rem"] <= 1)
            stock_val = sum((b["cost_price"] or 5) * b["current_qty"] for b in batches)
            # 日均销量（用当天前7天数据）
            v7_row = c.execute(
                "SELECT COALESCE(SUM(sale_qty),0)/7.0 AS v FROM sales_transaction"
                " WHERE store_id=? AND sale_time >= date(?,'-7 days') AND sale_time < ?",
                (si + 1, snap_day.isoformat(), snap_day.isoformat())).fetchone()
            v7 = v7_row["v"] or 0
            total_qty = sum(b["current_qty"] for b in batches)
            inv_days = round(total_qty / v7, 1) if v7 > 0 else None
            stockout_rate = round(stockout * 100.0 / max(total_sku, 1), 2)
            near_rate = round(near_exp * 100.0 / max(len(batches), 1), 2) if batches else 0
            c.execute(
                "INSERT INTO inventory_snapshot(snapshot_time, store_id, total_sku_count,"
                " stockout_sku_count, near_expiry_sku_count, urgent_expiry_sku_count,"
                " total_stock_value, avg_inventory_days, stockout_rate, near_expiry_rate)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (snap_day.isoformat() + " 08:00:00", si + 1, total_sku,
                 stockout, near_exp, urgent, round(stock_val, 2),
                 inv_days, stockout_rate, near_rate))

    # ---- 异常预警事件（alert_event，近30天，G7 Timeline 数据源）----
    alert_types = [
        ("near_expiry",  2, "红色临期预警",    "库存批次 #{rid} 效期剩余 ≤1天，需紧急处理"),
        ("near_expiry",  1, "黄色临期预警",    "库存批次 #{rid} 效期剩余 ≤3天，建议折扣促销"),
        ("high_loss",    1, "损耗异常警告",    "门店近7天损耗金额超过阈值，请核查"),
        ("stockout",     1, "缺货风险提示",    "商品库存不足安全库存，建议补货"),
        ("stockout",     2, "严重缺货预警",    "商品库存为零，已影响正常销售"),
    ]
    red_batches = c.execute(
        "SELECT batch_id, store_id FROM inventory_batch WHERE risk_level=2 LIMIT 10").fetchall()
    yellow_batches = c.execute(
        "SELECT batch_id, store_id FROM inventory_batch WHERE risk_level=1 LIMIT 8").fetchall()
    mgr_ids_list = [r["emp_id"] for r in
                    c.execute("SELECT emp_id FROM employee WHERE role_id=4").fetchall()]
    alert_rows = []
    for b in red_batches:
        days_ago = random.randint(0, 5)
        resolved = days_ago > 2
        alert_rows.append((
            b["store_id"], "near_expiry", 2,
            "红色临期预警：批次 #%d" % b["batch_id"],
            '{"batch_id":%d}' % b["batch_id"],
            "inventory_batch", b["batch_id"],
            1 if resolved else 0,
            mgr_ids_list[b["store_id"] - 1] if resolved else None,
            (TODAY - timedelta(days=days_ago - 1)).isoformat() + " 10:00:00" if resolved else None,
            "已完成折扣处理" if resolved else None,
            (TODAY - timedelta(days=days_ago)).isoformat() + " 08:30:00"
        ))
    for b in yellow_batches:
        days_ago = random.randint(0, 10)
        alert_rows.append((
            b["store_id"], "near_expiry", 1,
            "黄色临期预警：批次 #%d" % b["batch_id"],
            '{"batch_id":%d}' % b["batch_id"],
            "inventory_batch", b["batch_id"],
            0, None, None, None,
            (TODAY - timedelta(days=days_ago)).isoformat() + " 09:00:00"
        ))
    for si in range(8):
        days_ago = random.randint(1, 20)
        alert_rows.append((
            si + 1, "high_loss", 1,
            "损耗异常：%s 近7天损耗超阈值" % STORES[si][1].replace("星禾鲜品·", ""),
            None, "loss_record", None,
            random.choice([0, 1]), None, None, None,
            (TODAY - timedelta(days=days_ago)).isoformat() + " 14:00:00"
        ))
    c.executemany(
        "INSERT INTO alert_event(store_id, alert_type, alert_level, alert_title,"
        " alert_detail, related_table, related_id, is_resolved, resolved_by,"
        " resolved_at, resolve_comment, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        alert_rows)

    # ---- AI 模型训练日志（FR-09 / 模型可追溯）----
    c.execute(
        "INSERT INTO model_training_log(model_version, training_date, data_start_date,"
        " data_end_date, training_samples, mape_score, r2_score, status)"
        " VALUES ('v1.2.0', ?, ?, ?, ?, 14.6, 0.83, 1)",
        (TODAY.isoformat(), (TODAY - timedelta(days=HISTORY_DAYS)).isoformat(),
         TODAY.isoformat(), len(sales_rows)))

    conn.commit()

    # ---- 统计校验 ----
    for t in ["store", "product", "supplier", "employee", "sales_transaction",
              "inventory_batch", "purchase_order", "loss_record", "external_context",
              "category_daily_sales", "inventory_snapshot", "alert_event"]:
        n = c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        print("%-20s %d 条" % (t, n))
    conn.close()


if __name__ == "__main__":
    seed()
    print("模拟数据生成完成。演示账号统一密码：123456")
