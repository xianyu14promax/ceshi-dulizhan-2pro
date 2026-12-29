# PurrFeeder 智能宠物喂食器 · 合并交付版（Flask + PostgreSQL + 商家后台）

这是把两套半成品合成后的**统一交付工程**：

- **前台**：Python + Flask + Jinja2 服务端渲染的 7 个中文页面（`/`、`/products`、`/products/<id>`、`/cart`、`/login`、`/account`、`/policy`），样式沿用原独立站。
- **商家后台**：Flask 路由 `/admin`，界面复用原 `后台管理.html` 的布局与视觉，但**所有读写都走 `/api/admin/*` 真实接口并落 PostgreSQL**，不在浏览器 localStorage 里存业务数据。
- **数据库**：项目内置便携版 PostgreSQL（`data/pgruntime` + `data/pgdata`，监听 `127.0.0.1:55432`），无需另装数据库；后台的每次改动，另一个浏览器会话刷新前台页面即可看到。

## 一、启动方式

- **最简单**：双击项目根目录的 `start.bat`。脚本会用 `.venv` 启动应用，自动拉起便携 PostgreSQL，并打开浏览器。
- **命令行**（PowerShell，在项目根目录）：

```powershell
.\.venv\Scripts\python.exe app.py
```

- 换端口：`$env:PORT=5001; .\.venv\Scripts\python.exe app.py`
- 首次在别的电脑运行（没有 `.venv` 时）：`python -m venv .venv`，再 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
- 手动管理便携数据库：

```powershell
.\.venv\Scripts\python.exe tools\local_pg.py start
.\.venv\Scripts\python.exe tools\local_pg.py status
.\.venv\Scripts\python.exe tools\local_pg.py stop
```

## 二、访问地址与账号

| 项目 | 地址 / 账号 |
| --- | --- |
| 前台首页 | <http://127.0.0.1:5000/> |
| 商家后台 | <http://127.0.0.1:5000/admin>（前台页脚也有「商家后台」入口） |
| 管理员账号 | `admin` / `123456`（后台登录卡有「一键填入并登录」） |
| 买家演示账号 | 登录页可一键填入（`admin@purrfeeder.com` / `123456` 用于前台演示登录） |
| 优惠码 | `PURR10`（9 折、无门槛）、`WELCOME`（立减 $20） |

> 后台登录态用 Flask 服务端签名 session（`user_id`），`/api/admin/*` 全部在服务端校验 `is_admin = 1` 且 `status = 'active'`。未登录返回 401，普通买家调用后台接口返回 403。

## 三、后台功能（`/admin`，6 个面板全部落库）

| 面板 | 能做什么 | 落库接口 |
| --- | --- | --- |
| 数据看板 | 经营指标（销售额/订单数/待发货/用户数/商品数/低库存/缺货/售后待审核）、近 7 日订单趋势、状态分布、转化漏斗、最新订单 | `GET /api/admin/overview` |
| 商品管理 | 分类/状态筛选、搜索、分页；编辑名称/售价/划线原价/库存/上下架/**首页热门推荐**；快速补货 +50；全部补货到默认库存；前台同步显示已售罄/已下架 | `GET /api/admin/products`、`PUT /api/admin/products/<id>`、`POST /api/admin/products/<id>/toggle`、`POST /api/admin/products/restock` |
| 订单管理 | 状态 Tab（全部/待发货/已发货/运输中/已签收/售后中）带角标、搜索、详情时间线、发货（选物流公司+单号）、修改单号、推进到运输中/已签收、导出 CSV；8 秒轮询新订单 | `GET /api/admin/orders`、`GET /api/admin/orders/<order_no>`、`POST /api/admin/orders/<order_no>/ship`、`POST /api/admin/orders/<order_no>/status` |
| 售后审核 | 待审核/已通过/已退款/已驳回 Tab、审核通过、驳回（必填备注）、确认退款（订单标记已退款并**只回补一次库存**） | `GET /api/admin/returns`、`POST /api/admin/returns/<no>/review`、`POST /api/admin/returns/<no>/refund` |
| 优惠码 | 新建/编辑/删除/启用/停用、设置门槛/上限/过期时间；前台结算实时校验 | `GET/POST /api/admin/coupons`、`PUT/DELETE /api/admin/coupons/<code>`、`POST /api/admin/coupons/<code>/toggle` |
| 用户与订阅 | 用户列表（订单数、累计实付，已退款不计入）、重置密码、**禁用/启用账号**、删除账号（保留历史订单）；订阅邮箱添加/去重/复制/退订 | `GET /api/admin/users`、`POST /api/admin/users/password`、`POST /api/admin/users/<uid>/password`、`POST /api/admin/users/status`、`POST /api/admin/users/<uid>/status`、`DELETE /api/admin/users/<uid>`、`DELETE /api/admin/users/<email>`、`GET/POST /api/admin/subscribers`、`DELETE /api/admin/subscribers/<email>` |
| 演示工具 | 生成演示数据（24 笔订单、3 条售后、1169 条埋点）；重置业务数据（清空订单/售后/购物车/埋点，恢复商品与优惠码默认值，保留账号、订阅与管理员登录态） | `POST /api/admin/demo/seed`、`POST /api/admin/demo/reset` |

其它后台接口：`POST /api/admin/login`、`POST /api/admin/logout`、`GET /api/admin/me`。

## 四、数据库与业务约定

- **16 张表**：`categories`、`products`、`product_images`、`product_variants`、`reviews`、`users`、`user_prefs`、`addresses`、`carts`、`cart_items`、`coupons`、`orders`、`order_items`、`returns`、`subscriptions`、`events`。
- **幂等迁移**：`purrfeeder/db.py` 的 `ensure_migrations()` 在每次启动时执行 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`，老库平滑升级、不丢数据；`schema.sql` 也已同步新列。新增列：
  - `products.on_shelf`（上下架）、`products.hot_sort`（热销排序号）
  - `orders.status_logs_json`（状态时间线）、`orders.shipping_carrier`（物流公司）
  - `returns.review_note`、`reviewed_at`、`refunded_at`
  - `users.status`（`active` / `disabled`，禁用用户登录返回 403「该账号已被管理员禁用，无法登录」）
  - `coupons.expires_at`（空字符串表示永不过期）
- **优惠码约定**：`percent` 存**减免百分比**，`value = 10` 即 9 折（`PURR10` 为 10 → 9 折，无门槛）；`fixed` 存立减金额（`WELCOME` 为 20）。后台表单和 `services.apply_coupon` 使用同一套约定。
- **订单状态机**：`status_index` 0 已下单（待发货）→ 1 已发货 → 2 运输中 → 3 已签收，只能单向前进；`status_logs_json` 记录每次状态变化 `{status, time}`。发货后才能改单号（改单号不重复写日志）；退款后 `orders.status = '已退款'`，履约进度 `status_index` 保留，前台账户页同步显示退款结果与审核备注。
- **库存**：下单事务内原子扣减 `UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?`，库存不足回滚；退款把订单明细数量加回库存，仅 `已通过 → 已退款` 成功时执行一次。
- **埋点与漏斗映射**（`events.event` → 数据看板）：`page_view` = 浏览（UV）、`view_item` = 商品详情、`add_to_cart` = 加购、`begin_checkout` = 发起结算、`purchase` = 成交。前台在 `static/js/pf-store.js` 的 `track()` 中携带 `visitorId()`（localStorage 仅存匿名访客编号 `pf_vid`，不存任何业务数据）。
- **演示数据**：生成演示数据追加 24 笔订单（`PF<日期>-S<n>`，待发货 8 / 已发货 6 / 运输中 5 / 已签收 5）、3 条售后和 1169 条埋点；重置业务数据 `TRUNCATE ... RESTART IDENTITY` 并恢复 29 个商品、商品 1 变体库存（45/60/80/120）与 `PURR10`/`WELCOME`，保留用户、订阅和管理员登录态。

## 五、测试说明

所有测试使用独立测试库 `purrfeeder_test`（同一套便携 PostgreSQL 实例），不会动开发库 `purrfeeder`。

```powershell
# 1) 单元/接口测试（25 项，约 3.5 分钟）
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v

# 2) 前台浏览器端到端（Playwright + 本机 Edge，15 步）
.\.venv\Scripts\python.exe tests\e2e_browser.py

# 3) 后台浏览器端到端（Playwright + 本机 Edge，12 步，独立端口 5078）
$env:PF_SHOT_DIR = "D:\Users\xianyu\Desktop\期末材料\测试脚本\flask_admin_shots"
.\.venv\Scripts\python.exe tests\e2e_admin_browser.py
```

- `tests/test_app.py`（12 项）：原有前台接口/页面测试。
- `tests/test_markup.py`（3 项）：模板/静态资源引用与 id 审计。
- `tests/test_admin_api.py`（10 项）：迁移列、后台门禁与买家 403、锁定用户、商品与热销及前台同步、订单发货推进与账户同步、售后驳回→重提→通过→退款、优惠码与结算联动、用户/订阅/禁用、演示数据与重置。
- 对原有测试脚本的修改：`tests/e2e_browser.py` 三处登录后跳转等待由通配 `**/account**` 改为精确正则并等待 `networkidle`，修复测试脚本自身在 `/login?next=/account` 上的竞态（产品代码未因此放宽）；`tests/test_admin_api.py` 的 2 处断言按实际约定校正（驳回后的 `afterSaleStatus` 为「售后已驳回」；`POST /api/newsletter` 返回 201）。
- `tests/evidence/`：关键截图与 SQL 查库证据（见 `交付说明.md`）。

## 六、目录结构

```text
PurrFeeder_最终交付/
├── app.py                     # 启动入口（自动拉起便携 PostgreSQL）
├── start.bat                  # Windows 一键启动
├── requirements.txt           # Flask、psycopg
├── README.md                  # 本文件
├── 交付说明.md                 # 合并交付说明（完成度、自测结果、演示说明）
├── purrfeeder/
│   ├── __init__.py            # create_app、注册前台/后台 Blueprint
│   ├── views.py               # 页面路由（含 /admin）
│   ├── auth.py                # /api/auth/*（含禁用账号拦截）
│   ├── api.py                 # /api/* 前台业务接口
│   ├── admin_api.py           # /api/admin/* 商家后台接口（新建）
│   ├── services.py            # 业务逻辑（上下架过滤、优惠码、库存、售后、状态日志）
│   ├── db.py                  # 数据库连接 + 幂等迁移 ensure_migrations()
│   ├── schema.sql             # 表结构（含新增列）
│   ├── seed_data.py           # 29 个商品、规格、评价、优惠码、admin 账号
│   └── i18n.py
├── templates/                 # 前台 7 页 + admin.html（商家后台）
├── static/
│   ├── css/                   # 原站样式 + pf-fixes.css + pf-app.css
│   ├── js/                    # pf-store.js、pf-admin.js（后台全部异步逻辑）与页面脚本
│   └── images/
├── tests/                     # 单元/接口测试 + 两套浏览器 E2E + evidence 证据
├── tools/local_pg.py          # 便携 PostgreSQL 启动/停止/建库
└── data/                      # pgdata 数据目录 + pgruntime 便携运行时（gitignore）
```

## 七、留给第二步（补齐老师其余要求）的扩展点

目前**尚未做**、按计划留给《PurrFeeder_合并提示词_第二步_补齐老师8条要求.md》的三块：

1. **邮箱 / 短信验证码**：`users` 表暂无 `email_verified`、`phone`、`phone_verified` 与验证码表；注册/登录入口在 `purrfeeder/auth.py`（`/api/auth/register`、`/api/auth/login`、`/api/auth/forgot`）与 `templates/login.html`、`static/js/page-login.js`，可新增 `verification_codes` 表与发送/校验接口，后台用户列表可顺带展示验证状态。
2. **轮播图后台管理**：首页 Hero 目前是 `templates/home.html` 里写死的服务端渲染区块；可新增 `banners` 表 + `/api/admin/banners` CRUD + 后台「内容管理」面板，首页 `views.home` 改读数据库。
3. **模拟支付收银台**：下单目前只保存 `payment_method` / `payment_name` 并直接生成「已下单」订单；可在 `services.create_order` 之后增加 `payment_status` 字段与 `/api/payments/mock/*`（创建支付单、确认支付、取消），前台 `templates/cart.html` + `page-cart.js` 下单后跳收银台，后台订单面板增加支付状态筛选。
4. 其它已预留的口子：`products.hot_sort`（热销排序）、`coupons.expires_at`（优惠码过期）已在表结构、迁移与后台接口中生效，第二步可直接做管理界面。