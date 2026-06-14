# -*- coding: utf-8 -*-
"""
鲜链智补原型 - 接口联调测试脚本
学生4：开发与集成工程师
模拟 6 角色走完整业务闭环：AI建议 → 采购审核 → 供应商确认 → 扫码入库 → 临期处理 → 看板复盘
同时验证业务规则拦截（BR-02/04/05/08）与权限矩阵（403拦截）。
运行前先启动 app.py。输出即《接口联调记录》的测试依据。
"""
import json
import requests

BASE = "http://127.0.0.1:5000"
results = []


def log(case_id, name, method, url, payload, resp, expect, ok):
    status = "通过" if ok else "失败"
    results.append({
        "case": case_id, "name": name, "method": method, "url": url,
        "payload": payload, "http": resp.status_code,
        "resp": resp.text[:300], "expect": expect, "result": status,
    })
    print("[%s] %s %s -> HTTP %d (%s)" % (case_id, method, url, resp.status_code, status))


def login(code):
    s = requests.Session()
    r = s.post(BASE + "/api/login", json={"emp_code": code, "password": "123456"})
    assert r.status_code == 200, "登录失败 " + code + ": " + r.text
    return s


def main():
    # ============ 1. 认证与权限 ============
    s_anon = requests.Session()
    r = s_anon.get(BASE + "/api/suggestions")
    log("T01", "未登录访问业务接口被拦截", "GET", "/api/suggestions", None, r,
        "401 未登录", r.status_code == 401)

    r = requests.post(BASE + "/api/login", json={"emp_code": "E003", "password": "wrong"})
    log("T02", "错误密码登录被拒绝", "POST", "/api/login",
        {"emp_code": "E003", "password": "***"}, r, "401 密码错误", r.status_code == 401)

    purchaser = login("E003")
    manager = login("E101")
    clerk = login("E201")
    supplier = login("E900")
    hq = login("E002")
    print("5 个角色登录成功")

    # 权限矩阵：店员不可审核补货建议
    r = clerk.post(BASE + "/api/suggestions/1/review", json={"action": "accept"})
    log("T03", "权限矩阵拦截：店员审核补货建议", "POST", "/api/suggestions/1/review",
        {"action": "accept"}, r, "403 无权限", r.status_code == 403)

    # 权限矩阵：店长不可手动生成建议（仅采购/管理员）
    r = manager.post(BASE + "/api/suggestions/generate", json={})
    log("T04", "权限矩阵拦截：店长生成AI建议", "POST", "/api/suggestions/generate",
        {}, r, "403 无权限", r.status_code == 403)

    # ============ 2. AI 补货建议（UC-02/03） ============
    r = purchaser.post(BASE + "/api/suggestions/generate", json={})
    log("T05", "采购专员触发当日AI建议生成", "POST", "/api/suggestions/generate",
        {}, r, "200 created>=0（当日已存在则0）", r.status_code == 200)

    r = purchaser.get(BASE + "/api/suggestions")
    data = r.json()
    items = data["items"]
    pend = [x for x in items if x["review_status"] == 0]
    low = [x for x in pend if x["need_manual"]]
    normal = [x for x in pend if not x["need_manual"]]
    log("T06", "查询今日AI建议列表", "GET", "/api/suggestions", None, r,
        "200 返回建议含置信度/风险等级", r.status_code == 200 and len(items) > 0)
    print("   待审 %d 条，其中低置信度 %d 条" % (len(pend), len(low)))

    # BR-04：低置信度无意见直接接受 -> 拦截
    if low:
        sid = low[0]["suggestion_id"]
        r = purchaser.post(BASE + "/api/suggestions/%d/review" % sid,
                           json={"action": "accept", "comment": ""})
        log("T07", "BR-04拦截：低置信度建议无人工意见不得通过", "POST",
            "/api/suggestions/%d/review" % sid, {"action": "accept"}, r,
            "400 必须填写人工复核意见", r.status_code == 400)
        r = purchaser.post(BASE + "/api/suggestions/%d/review" % sid,
                           json={"action": "accept",
                                 "comment": "新品历史数据不足，已电话与店长确认当前动销正常，按建议量下单"})
        log("T08", "低置信度建议填写复核意见后通过", "POST",
            "/api/suggestions/%d/review" % sid, {"action": "accept", "comment": "…"}, r,
            "200 通过并并入采购单", r.status_code == 200)

    # BR-05：调整必须填原因
    if len(normal) >= 2:
        sid = normal[0]["suggestion_id"]
        r = purchaser.post(BASE + "/api/suggestions/%d/review" % sid,
                           json={"action": "adjust", "qty": 99, "comment": ""})
        log("T09", "BR-05拦截：调整AI建议未填原因", "POST",
            "/api/suggestions/%d/review" % sid, {"action": "adjust", "qty": 99}, r,
            "400 必须填写原因", r.status_code == 400)
        r = purchaser.post(BASE + "/api/suggestions/%d/review" % sid,
                           json={"action": "adjust", "qty": normal[0]["suggested_order_qty"] + 10,
                                 "comment": "本周末社区团购活动，预计需求上浮，人工上调10件"})
        log("T10", "调整AI建议（保留原建议量+原因）", "POST",
            "/api/suggestions/%d/review" % sid, {"action": "adjust", "qty": "+10"}, r,
            "200 调整成功", r.status_code == 200)
        order_code = r.json().get("order_code")

        sid2 = normal[1]["suggestion_id"]
        r = purchaser.post(BASE + "/api/suggestions/%d/review" % sid2,
                           json={"action": "accept", "comment": ""})
        log("T11", "接受正常置信度AI建议", "POST",
            "/api/suggestions/%d/review" % sid2, {"action": "accept"}, r,
            "200 接受并生成/并入采购单", r.status_code == 200)

    # 预测明细下钻（AI可解释性）
    sid_any = items[0]["suggestion_id"]
    r = purchaser.get(BASE + "/api/suggestions/%d/forecast" % sid_any)
    log("T12", "AI预测过程下钻（天气/节假日因子可解释）", "GET",
        "/api/suggestions/%d/forecast" % sid_any, None, r,
        "200 返回逐日预测与BR-03公式", r.status_code == 200 and "formula" in r.json())

    # 为供应商协同用例准备：再通过若干条绿源供货商品的建议，确保供应商至少有2张待确认订单
    r = purchaser.get(BASE + "/api/suggestions")
    greens = [x for x in r.json()["items"]
              if x["review_status"] == 0 and not x["need_manual"]
              and (x.get("supplier_name") or "").startswith("绿源")]
    seen_stores = set()
    for g in greens:
        if len(seen_stores) >= 2:
            break
        if g["store_id"] in seen_stores:
            continue
        rr = purchaser.post(BASE + "/api/suggestions/%d/review" % g["suggestion_id"],
                            json={"action": "accept", "comment": ""})
        if rr.status_code == 200:
            seen_stores.add(g["store_id"])

    # ============ 3. 供应商订单协同（UC-04） ============
    r = supplier.get(BASE + "/api/orders")
    sup_orders = r.json()["items"]
    log("T13", "R5供应商隔离：仅看到自己的订单", "GET", "/api/orders", None, r,
        "200 全部订单 supplier_id=1",
        r.status_code == 200 and all(o["supplier_id"] == 1 for o in sup_orders))

    pending_orders = [o for o in sup_orders if o["order_status"] == 1]
    confirmed_order = None
    if pending_orders:
        oid = pending_orders[0]["order_id"]
        r = supplier.post(BASE + "/api/orders/%d/confirm" % oid, json={"action": "confirm"})
        log("T14", "供应商在线确认订单与交期", "POST", "/api/orders/%d/confirm" % oid,
            {"action": "confirm"}, r, "200 状态→供应商已确认", r.status_code == 200)
        confirmed_order = pending_orders[0]

    # 缺货替代（BR-09 二次确认）
    if len(pending_orders) >= 2:
        o2 = pending_orders[1]
        r = supplier.post(BASE + "/api/orders/%d/confirm" % o2["order_id"],
                          json={"action": "substitute", "detail_id": o2["details"][0]["detail_id"],
                                "replacement_product_id": 2,
                                "reason": "原商品产地断货，建议替换为本地番茄"})
        log("T15", "供应商反馈缺货替代", "POST", "/api/orders/%d/confirm" % o2["order_id"],
            {"action": "substitute"}, r, "200 状态→缺货替代待确认", r.status_code == 200)
        r = purchaser.post(BASE + "/api/orders/%d/approve-substitute" % o2["order_id"],
                           json={"accept": True})
        log("T16", "BR-09：采购专员二次确认缺货替代", "POST",
            "/api/orders/%d/approve-substitute" % o2["order_id"], {"accept": True}, r,
            "200 替代生效", r.status_code == 200)

    # ============ 4. 扫码入库（UC-01 / BR-02） ============
    r = clerk.get(BASE + "/api/inbound/pending")
    pend_orders = r.json()["items"]
    log("T17", "店员查询本店待收货订单", "GET", "/api/inbound/pending", None, r,
        "200 仅本店订单", r.status_code == 200)

    if pend_orders:
        od = pend_orders[0]
        dt = od["details"][0]
        # BR-02：缺效期 -> 拦截
        r = clerk.post(BASE + "/api/inbound", json={
            "order_id": od["order_id"], "product_id": dt["product_id"],
            "production_date": "2026-06-12", "expiry_date": "",
            "receive_qty": dt["order_qty"]})
        log("T18", "BR-02拦截：效期缺失不得入库", "POST", "/api/inbound",
            {"expiry_date": "(空)"}, r, "400 必填校验", r.status_code == 400)
        # 正常入库
        r = clerk.post(BASE + "/api/inbound", json={
            "order_id": od["order_id"], "product_id": dt["product_id"],
            "production_date": "2026-06-12", "expiry_date": "2026-06-19",
            "receive_qty": dt["order_qty"], "temperature_record": 4.0})
        log("T19", "扫码入库生成可追溯批次", "POST", "/api/inbound",
            {"receive_qty": dt["order_qty"]}, r,
            "200 返回批次号，更新订单收货进度", r.status_code == 200)
        # 超量收货 -> 拦截
        r = clerk.post(BASE + "/api/inbound", json={
            "order_id": od["order_id"], "product_id": dt["product_id"],
            "production_date": "2026-06-12", "expiry_date": "2026-06-19",
            "receive_qty": 9999})
        log("T20", "实收超订购量拦截（UC-01异常分支）", "POST", "/api/inbound",
            {"receive_qty": 9999}, r, "400 数量核对提示", r.status_code == 400)

    # ============ 5. 临期任务（UC-05/06 / BR-06/07/08） ============
    r = manager.get(BASE + "/api/expiry/tasks")
    tasks = r.json()["items"]
    log("T21", "临期风险扫描（BR-06三级分级）", "GET", "/api/expiry/tasks", None, r,
        "200 返回黄/红任务", r.status_code == 200)
    print("   店长1号本店任务 %d 条" % len(tasks))

    # 店员尝试处理 -> 403（BR-07 必须店长）
    if tasks:
        t = tasks[0]
        r = clerk.post(BASE + "/api/expiry/handle",
                       json={"batch_id": t["batch_id"], "action": "discount", "discount_rate": 0.7})
        log("T22", "BR-07拦截：店员不可确认折扣", "POST", "/api/expiry/handle",
            {"action": "discount"}, r, "403 仅店长", r.status_code == 403)
        # 店长折扣
        r = manager.post(BASE + "/api/expiry/handle",
                         json={"batch_id": t["batch_id"], "action": "discount", "discount_rate": 0.7})
        log("T23", "店长确认临期折扣（生成促销记录）", "POST", "/api/expiry/handle",
            {"action": "discount", "rate": 0.7}, r, "200 促销记录生成", r.status_code == 200)
    if len(tasks) >= 2:
        t2 = tasks[1]
        # BR-08：报损不填原因 -> 拦截
        r = manager.post(BASE + "/api/expiry/handle",
                         json={"batch_id": t2["batch_id"], "action": "loss",
                               "qty": 1, "loss_category": 0, "reason": ""})
        log("T24", "BR-08拦截：损耗原因不得为空", "POST", "/api/expiry/handle",
            {"action": "loss", "reason": "(空)"}, r, "400 原因必填", r.status_code == 400)
        r = manager.post(BASE + "/api/expiry/handle",
                         json={"batch_id": t2["batch_id"], "action": "loss",
                               "qty": min(2, t2["current_qty"]), "loss_category": 0,
                               "handling_method": 0,
                               "reason": "效期到期，折扣后仍剩余，按规定销毁"})
        log("T25", "店长确认报损（更新库存+损耗台账）", "POST", "/api/expiry/handle",
            {"action": "loss"}, r, "200 报损成功", r.status_code == 200)
    if len(tasks) >= 3:
        t3 = tasks[2]
        r = manager.post(BASE + "/api/expiry/handle",
                         json={"batch_id": t3["batch_id"], "action": "transfer",
                               "to_store_id": 3, "qty": min(2, t3["current_qty"]),
                               "reason": "本店销速不足，调往万里店（高动销）消化"})
        log("T26", "店长发起调拨（批次随调拨转移）", "POST", "/api/expiry/handle",
            {"action": "transfer"}, r, "200 调拨成功", r.status_code == 200)

    # ============ 6. 看板与复盘（UC-07/08 / R1） ============
    r = hq.get(BASE + "/api/dashboard/summary")
    log("T27", "总部经营看板KPI", "GET", "/api/dashboard/summary", None, r,
        "200 销售/损耗/周转/任务数", r.status_code == 200)
    r = hq.get(BASE + "/api/dashboard/trend")
    log("T28", "30天销售趋势+损耗分布", "GET", "/api/dashboard/trend", None, r,
        "200 图表数据", r.status_code == 200)

    # R1 数据隔离验证：店长库存只含本店
    r = manager.get(BASE + "/api/inventory")
    inv = r.json()["items"]
    log("T29", "R1数据隔离：店长仅见本店库存", "GET", "/api/inventory", None, r,
        "200 全部 store_id=1",
        r.status_code == 200 and all(b["store_id"] == 1 for b in inv))

    r = hq.get(BASE + "/api/ailog")
    d = r.json()
    log("T30", "AI复盘与审计日志（R3/R7快照）", "GET", "/api/ailog", None, r,
        "200 审计日志含AI快照与人工决策",
        r.status_code == 200 and len(d["audit"]) > 0 and len(d["reviews"]) > 0)

    # 供应商访问库存 -> 403
    r = supplier.get(BASE + "/api/inventory")
    log("T31", "权限矩阵拦截：供应商无库存权限", "GET", "/api/inventory", None, r,
        "403 拦截", r.status_code == 403)

    # ============ 汇总 ============
    passed = sum(1 for x in results if x["result"] == "通过")
    print("\n========== 联调结果：%d/%d 通过 ==========" % (passed, len(results)))
    with open("integration_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("明细已写入 integration_results.json")


if __name__ == "__main__":
    main()
