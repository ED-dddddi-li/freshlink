# 鲜链智补（FreshLink）原型系统 — 启动说明

学生4：开发与集成工程师 交付物（原型系统 + 页面实现）

## 环境要求

- Python 3.x（已验证 Anaconda 自带环境）
- 依赖：Flask、requests（联调脚本用）、python-docx（文档生成用），见 requirements.txt
- 无需联网：图表库 Chart.js 已置于 static/ 本地

## 启动步骤

```bash
python seed.py     # ① 初始化数据库并生成模拟数据（重复执行会重建，约5秒）
python app.py      # ② 启动系统
# ③ 浏览器访问 http://127.0.0.1:5000
```

## 演示账号（密码统一 123456）

| 工号 | 角色 | 主要演示页面 |
|------|------|--------------|
| E003 | 采购专员 | AI补货建议审核（接受/调整/驳回、低置信度拦截） |
| E900 | 供应商（绿源） | 采购订单确认、缺货替代 |
| E201 | 门店店员（梅川路店） | 扫码入库（效期必填拦截） |
| E101 | 门店店长（梅川路店） | 临期任务处理（折扣/调拨/报损） |
| E002 | 总部运营 | 经营看板、AI复盘与审计 |
| E001 | 超级管理员 | 全部页面 |

完整课堂演示脚本见《04_AI功能演示说明.docx》第四节。

## 联调测试

启动 app.py 后另开终端执行：

```bash
python test_integration.py    # 31个用例：业务闭环 + 规则拦截 + 权限拦截
```

结果输出至 integration_results.json，《03_接口联调记录.docx》由 generate_docs.py 据此生成。

## 文件结构

```
app.py               Flask 应用（API网关 + 核心业务处理引擎 + 权限控制）
ai_engine.py         AI预测引擎（销量预测 / 智能补货 / 临期风险分级）
db.py                数据库层（19张表，严格对应学生3《05_数据字典》）
seed.py              模拟数据生成（8门店/17商品/180天销售流水）
test_integration.py  接口联调测试脚本
generate_docs.py     Word 交付文档生成脚本
templates/           7个页面（登录/看板/建议审核/订单/入库/库存/临期/AI复盘）
static/              样式、公共JS、Chart.js（本地化）
freshlink.db         SQLite 数据库（seed.py 生成）
```
