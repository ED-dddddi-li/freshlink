# -*- coding: utf-8 -*-
"""
鲜链智补（FreshLink）原型系统 - 数据库层
学生4：开发与集成工程师
表结构严格遵循学生3《05_数据字典.docx》的 22 张表定义（v2新增3张聚合表）。
SQLite 用于课程原型演示，生产环境按集成架构图替换为 MySQL。
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "freshlink.db")

SCHEMA = """
-- ============ 一、主数据表（6张） ============

CREATE TABLE IF NOT EXISTS store (
    store_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    store_code      VARCHAR(20) NOT NULL UNIQUE,
    store_name      VARCHAR(100) NOT NULL,
    community       VARCHAR(100) NOT NULL,
    address         VARCHAR(200),
    area_sqm        DECIMAL(8,2),
    fridge_capacity INTEGER,
    manager_id      INTEGER REFERENCES employee(emp_id),
    phone           VARCHAR(20),
    opening_date    DATE NOT NULL,
    status          TINYINT NOT NULL DEFAULT 1 CHECK(status IN (0,1,2)),
    created_at      DATETIME NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      DATETIME NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS product (
    product_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code        VARCHAR(20) NOT NULL UNIQUE,
    product_name        VARCHAR(200) NOT NULL,
    category_id         INTEGER NOT NULL REFERENCES category(category_id),
    specification       VARCHAR(100),
    unit                VARCHAR(10) NOT NULL,
    shelf_life_days     INTEGER NOT NULL CHECK(shelf_life_days >= 1),
    standard_price      DECIMAL(10,2) NOT NULL CHECK(standard_price >= 0),
    cost_price          DECIMAL(10,2) CHECK(cost_price >= 0),
    safety_stock        INTEGER NOT NULL CHECK(safety_stock >= 0),
    default_supplier_id INTEGER REFERENCES supplier(supplier_id),
    is_perishable       TINYINT NOT NULL CHECK(is_perishable IN (0,1)),
    barcode             VARCHAR(50),
    status              TINYINT NOT NULL DEFAULT 1 CHECK(status IN (0,1))
);

CREATE TABLE IF NOT EXISTS category (
    category_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    category_code      VARCHAR(20) NOT NULL UNIQUE,
    category_name      VARCHAR(50) NOT NULL,
    parent_category_id INTEGER REFERENCES category(category_id),
    sort_order         INTEGER NOT NULL DEFAULT 0,
    status             TINYINT NOT NULL DEFAULT 1 CHECK(status IN (0,1))
);

CREATE TABLE IF NOT EXISTS supplier (
    supplier_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_code    VARCHAR(20) NOT NULL UNIQUE,
    company_name     VARCHAR(200) NOT NULL,
    supply_category  VARCHAR(200),
    contact_person   VARCHAR(50),
    contact_phone    VARCHAR(20),
    payment_terms    INTEGER CHECK(payment_terms >= 0),
    delivery_cycle   INTEGER,
    min_order_amount DECIMAL(10,2) CHECK(min_order_amount >= 0),
    on_time_rate     DECIMAL(5,2) CHECK(on_time_rate BETWEEN 0 AND 100),
    quality_score    DECIMAL(5,2) CHECK(quality_score BETWEEN 0 AND 100),
    status           TINYINT NOT NULL DEFAULT 1 CHECK(status IN (0,1))
);

CREATE TABLE IF NOT EXISTS employee (
    emp_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_code      VARCHAR(20) NOT NULL UNIQUE,
    emp_name      VARCHAR(50) NOT NULL,
    role_id       INTEGER NOT NULL REFERENCES role(role_id),
    store_id      INTEGER REFERENCES store(store_id),
    phone         VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    status        TINYINT NOT NULL DEFAULT 1 CHECK(status IN (0,1))
);

CREATE TABLE IF NOT EXISTS role (
    role_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    role_code VARCHAR(30) NOT NULL UNIQUE,
    role_name VARCHAR(50) NOT NULL,
    role_desc VARCHAR(200)
);

-- ============ 二、业务数据表（9张） ============

CREATE TABLE IF NOT EXISTS inventory_batch (
    batch_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id          INTEGER NOT NULL REFERENCES store(store_id),
    product_id        INTEGER NOT NULL REFERENCES product(product_id),
    purchase_order_id INTEGER REFERENCES purchase_order(order_id),
    production_date   DATE NOT NULL,
    expiry_date       DATE NOT NULL,
    inbound_date      DATE NOT NULL,
    inbound_qty       INTEGER NOT NULL CHECK(inbound_qty >= 0),
    current_qty       INTEGER NOT NULL CHECK(current_qty >= 0),
    unit_cost         DECIMAL(10,2),
    risk_level        TINYINT NOT NULL DEFAULT 0 CHECK(risk_level IN (0,1,2))
);

CREATE TABLE IF NOT EXISTS sales_transaction (
    transaction_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id        INTEGER NOT NULL REFERENCES store(store_id),
    product_id      INTEGER NOT NULL REFERENCES product(product_id),
    batch_id        INTEGER REFERENCES inventory_batch(batch_id),
    sale_time       DATETIME NOT NULL,
    sale_qty        INTEGER NOT NULL CHECK(sale_qty > 0),
    unit_price      DECIMAL(10,2) NOT NULL CHECK(unit_price >= 0),
    total_amount    DECIMAL(12,2) NOT NULL CHECK(total_amount >= 0),
    discount_amount DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK(discount_amount >= 0),
    promotion_tag   VARCHAR(50),
    weather         VARCHAR(20),
    is_holiday      TINYINT NOT NULL DEFAULT 0 CHECK(is_holiday IN (0,1))
);

CREATE TABLE IF NOT EXISTS replenish_suggestion (
    suggestion_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id            INTEGER NOT NULL REFERENCES store(store_id),
    product_id          INTEGER NOT NULL REFERENCES product(product_id),
    suggestion_date     DATE NOT NULL,
    predicted_sales_3d  INTEGER NOT NULL CHECK(predicted_sales_3d >= 0),
    current_stock       INTEGER NOT NULL CHECK(current_stock >= 0),
    in_transit_qty      INTEGER NOT NULL CHECK(in_transit_qty >= 0),
    suggested_order_qty INTEGER NOT NULL CHECK(suggested_order_qty >= 0),
    model_confidence    DECIMAL(5,2) NOT NULL CHECK(model_confidence BETWEEN 0 AND 1),
    shortage_risk       TINYINT NOT NULL CHECK(shortage_risk BETWEEN 0 AND 3),
    review_status       TINYINT NOT NULL DEFAULT 0 CHECK(review_status BETWEEN 0 AND 3),
    reviewer_id         INTEGER REFERENCES employee(emp_id),
    review_comment      VARCHAR(500),
    original_suggestion INTEGER
);

CREATE TABLE IF NOT EXISTS purchase_order (
    order_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code             VARCHAR(30) NOT NULL UNIQUE,
    store_id               INTEGER NOT NULL REFERENCES store(store_id),
    supplier_id            INTEGER NOT NULL REFERENCES supplier(supplier_id),
    order_type             TINYINT NOT NULL DEFAULT 1 CHECK(order_type IN (1,2)),
    order_status           TINYINT NOT NULL DEFAULT 0 CHECK(order_status BETWEEN 0 AND 7),
    created_by             INTEGER NOT NULL REFERENCES employee(emp_id),
    order_date             DATETIME NOT NULL DEFAULT (datetime('now','localtime')),
    expected_delivery_date DATE NOT NULL,
    actual_delivery_date   DATE,
    total_amount           DECIMAL(12,2) NOT NULL DEFAULT 0 CHECK(total_amount >= 0)
);

CREATE TABLE IF NOT EXISTS purchase_order_detail (
    detail_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id               INTEGER NOT NULL REFERENCES purchase_order(order_id),
    product_id             INTEGER NOT NULL REFERENCES product(product_id),
    order_qty              INTEGER NOT NULL CHECK(order_qty > 0),
    received_qty           INTEGER NOT NULL DEFAULT 0 CHECK(received_qty >= 0),
    unit_price             DECIMAL(10,2) NOT NULL CHECK(unit_price >= 0),
    replacement_product_id INTEGER REFERENCES product(product_id)
);

CREATE TABLE IF NOT EXISTS receiving_record (
    receiving_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id           INTEGER NOT NULL REFERENCES purchase_order(order_id),
    store_id           INTEGER NOT NULL REFERENCES store(store_id),
    received_by        INTEGER NOT NULL REFERENCES employee(emp_id),
    receive_time       DATETIME NOT NULL,
    product_id         INTEGER NOT NULL REFERENCES product(product_id),
    batch_code         VARCHAR(50) NOT NULL,
    production_date    DATE NOT NULL,
    expiry_date        DATE NOT NULL,
    receive_qty        INTEGER NOT NULL CHECK(receive_qty >= 0),
    reject_qty         INTEGER NOT NULL DEFAULT 0 CHECK(reject_qty >= 0),
    reject_reason      VARCHAR(200),
    quality_check      TINYINT NOT NULL DEFAULT 1 CHECK(quality_check IN (0,1,2)),
    temperature_record DECIMAL(4,1)
);

CREATE TABLE IF NOT EXISTS loss_record (
    loss_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id        INTEGER NOT NULL REFERENCES inventory_batch(batch_id),
    store_id        INTEGER NOT NULL REFERENCES store(store_id),
    product_id      INTEGER NOT NULL REFERENCES product(product_id),
    loss_date       DATE NOT NULL,
    loss_qty        INTEGER NOT NULL CHECK(loss_qty > 0),
    loss_amount     DECIMAL(10,2) NOT NULL CHECK(loss_amount >= 0),
    loss_category   TINYINT NOT NULL CHECK(loss_category BETWEEN 0 AND 5),
    loss_reason     VARCHAR(500) NOT NULL,
    handling_method TINYINT NOT NULL CHECK(handling_method BETWEEN 0 AND 3),
    confirmed_by    INTEGER NOT NULL REFERENCES employee(emp_id)
);

CREATE TABLE IF NOT EXISTS transfer_record (
    transfer_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    from_store_id   INTEGER NOT NULL REFERENCES store(store_id),
    to_store_id     INTEGER NOT NULL REFERENCES store(store_id),
    product_id      INTEGER NOT NULL REFERENCES product(product_id),
    batch_id        INTEGER NOT NULL REFERENCES inventory_batch(batch_id),
    transfer_qty    INTEGER NOT NULL CHECK(transfer_qty > 0),
    transfer_reason VARCHAR(500) NOT NULL,
    transfer_status TINYINT NOT NULL DEFAULT 0 CHECK(transfer_status BETWEEN 0 AND 3),
    requested_by    INTEGER NOT NULL REFERENCES employee(emp_id),
    approved_by     INTEGER REFERENCES employee(emp_id)
);

CREATE TABLE IF NOT EXISTS promotion_record (
    promotion_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id      INTEGER NOT NULL REFERENCES store(store_id),
    product_id    INTEGER NOT NULL REFERENCES product(product_id),
    batch_id      INTEGER NOT NULL REFERENCES inventory_batch(batch_id),
    discount_type TINYINT NOT NULL CHECK(discount_type BETWEEN 0 AND 2),
    discount_rate DECIMAL(3,2) NOT NULL CHECK(discount_rate BETWEEN 0 AND 1),
    start_date    DATE NOT NULL,
    end_date      DATE NOT NULL,
    approved_by   INTEGER NOT NULL REFERENCES employee(emp_id)
);

-- ============ 三、报表与辅助表（4张） ============


CREATE TABLE IF NOT EXISTS store_daily_report (
    report_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date             DATE NOT NULL,
    store_id                INTEGER NOT NULL REFERENCES store(store_id),
    total_sales             DECIMAL(12,2) NOT NULL,
    order_count             INTEGER NOT NULL,
    gross_profit            DECIMAL(12,2) NOT NULL,
    gross_profit_rate       DECIMAL(5,2) NOT NULL,
    stockout_count          INTEGER NOT NULL,
    loss_amount             DECIMAL(10,2) NOT NULL,
    inventory_turnover_days DECIMAL(5,1),
    near_expiry_alert_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    log_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES employee(emp_id),
    action_type            VARCHAR(50) NOT NULL,
    target_table           VARCHAR(50) NOT NULL,
    target_id              INTEGER NOT NULL,
    old_value              TEXT,
    new_value              TEXT,
    ai_suggestion_snapshot TEXT,
    human_decision         VARCHAR(500),
    created_at             DATETIME NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS external_context (
    context_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    context_date     DATE NOT NULL UNIQUE,
    weather_type     VARCHAR(20),
    temperature_high DECIMAL(3,1),
    temperature_low  DECIMAL(3,1),
    is_holiday       TINYINT NOT NULL DEFAULT 0,
    holiday_name     VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS model_training_log (
    training_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    model_version    VARCHAR(20) NOT NULL,
    training_date    DATE NOT NULL,
    data_start_date  DATE NOT NULL,
    data_end_date    DATE NOT NULL,
    training_samples INTEGER NOT NULL,
    mape_score       DECIMAL(5,2),
    r2_score         DECIMAL(5,2),
    status           TINYINT NOT NULL DEFAULT 0
);

-- ============ 四、看板数据聚合表（3张，学生3新增 v2）============

CREATE TABLE IF NOT EXISTS category_daily_sales (
    summary_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date  DATE    NOT NULL,
    store_id     INTEGER NOT NULL REFERENCES store(store_id),
    category_id  INTEGER NOT NULL REFERENCES category(category_id),
    sales_amount DECIMAL(12,2) NOT NULL,
    sales_qty    INTEGER NOT NULL,
    sales_ratio  DECIMAL(5,2)  NOT NULL,
    gross_profit DECIMAL(12,2) NOT NULL,
    loss_amount  DECIMAL(10,2) NOT NULL,
    stockout_count INTEGER NOT NULL DEFAULT 0,
    generated_at DATETIME NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS inventory_snapshot (
    snapshot_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_time           DATETIME NOT NULL,
    store_id                INTEGER NOT NULL REFERENCES store(store_id),
    total_sku_count         INTEGER NOT NULL,
    stockout_sku_count      INTEGER NOT NULL,
    near_expiry_sku_count   INTEGER NOT NULL,
    urgent_expiry_sku_count INTEGER NOT NULL,
    total_stock_value       DECIMAL(12,2) NOT NULL,
    avg_inventory_days      DECIMAL(5,1),
    stockout_rate           DECIMAL(5,2),
    near_expiry_rate        DECIMAL(5,2)
);

CREATE TABLE IF NOT EXISTS alert_event (
    alert_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id        INTEGER NOT NULL REFERENCES store(store_id),
    alert_type      VARCHAR(30)  NOT NULL,
    alert_level     TINYINT      NOT NULL CHECK(alert_level IN (0,1,2)),
    alert_title     VARCHAR(200) NOT NULL,
    alert_detail    TEXT,
    related_table   VARCHAR(50),
    related_id      INTEGER,
    is_resolved     TINYINT NOT NULL DEFAULT 0 CHECK(is_resolved IN (0,1)),
    resolved_by     INTEGER REFERENCES employee(emp_id),
    resolved_at     DATETIME,
    resolve_comment VARCHAR(500),
    created_at      DATETIME NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE INDEX IF NOT EXISTS idx_sales_store_prod_time ON sales_transaction(store_id, product_id, sale_time);
CREATE INDEX IF NOT EXISTS idx_batch_store_prod ON inventory_batch(store_id, product_id);
CREATE INDEX IF NOT EXISTS idx_sugg_date ON replenish_suggestion(suggestion_date);
CREATE INDEX IF NOT EXISTS idx_cat_daily_date ON category_daily_sales(report_date, store_id);
CREATE INDEX IF NOT EXISTS idx_alert_store ON alert_event(store_id, created_at);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def write_audit(conn, user_id, action_type, target_table, target_id,
                old_value=None, new_value=None, ai_snapshot=None, decision=None):
    """权限规则 R3/R7：关键操作写入审计日志，人工修改 AI 建议时保留快照与原因"""
    conn.execute(
        "INSERT INTO audit_log(user_id, action_type, target_table, target_id,"
        " old_value, new_value, ai_suggestion_snapshot, human_decision)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (user_id, action_type, target_table, target_id, old_value, new_value, ai_snapshot, decision))


if __name__ == "__main__":
    init_db()
    print("数据库初始化完成：", DB_PATH)
