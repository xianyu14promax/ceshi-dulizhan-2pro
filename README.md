# PurrFeeder 智能宠物喂食器 · 最终交付版（Flask + PostgreSQL + 商家后台）

这是课程期末项目的统一交付工程，已按老师课件 8 条要求补齐全部功能：

- **前台**：Python + Flask + Jinja2 服务端渲染的中文页面：`/`、`/products`、`/products/<id>`、`/cart`、`/cashier`、`/login`、`/account`、`/policy`，样式沿用原独立站。
- **商家后台**：`/admin`，8 个面板（数据看板、商品、订单、售后、优惠码、用户与订阅、轮播与热销、评论管理），所有读写都走 `/api/admin/*` 真实接口并落 PostgreSQL，不使用 localStorage 存业务数据。
- **数据库**：内置便携版 PostgreSQL（`data/pgruntime` + `data/pgdata`，监听 `127.0.0.1:55432`），`start.bat` 一键拉起；后台的每次改动，另一个浏览器会话刷新前台页面即可看到。
- **第二步新增**：邮箱 6 位验证码注册/找回密码、模拟短信验证码登录、首页轮播图管理、热门产品展示与排序管理、一商品多图、多品类管理、商品评论发表与后台管理、首页热门评论、微信/支付宝 API 模拟支付收银台（预支付→模拟二维码→HMAC-SHA256 验签回调→订单状态机→取消回补库存）。

## 一、启动方式

- **最简单**：双击项目根目录 `start.bat`。脚本会用 `.venv` 启动应用，自动拉起便携 PostgreSQL，并打开浏览器。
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
| 模拟收银台 | 下单后自动跳转 `/cashier?order_no=...`，也可从账户页「待付款 → 去支付」进入 |
| 商家后台 | <http://127.0.0.1:5000/admin>（前台页脚也有「商家后台」入口） |
| 管理员账号 | `admin` / `123456`（后台登录卡有「一键填入并登录」；后台登录不需要验证码） |
| 买家演示账号 | 登录页可一键填入 `admin@purrfeeder.com` / `123456`；也可在登录页注册新买家、找回密码或短信验证码登录 |
| 优惠码 | `PURR10`（9 折、无门槛）、`WELCOME`（立减 $20） |

> 后台登录态用 Flask 服务端签名 session（`user_id`），`/api/admin/*` 全部在服务端校验 `is_admin = 1` 且 `status = 'active'`。未登录返回 401，普通买家调用后台接口返回 403。管理员账号不可被禁用或删除。

## 三、邮箱验证码 / 找回密码 / 短信验证码登录

### 1. 邮箱验证码（默认演示模式）

- 注册页：填写邮箱后点「获取验证码」→ 调 `POST /api/auth/send-code`（`purpose=register`）→ 输入 6 位邮箱验证码后提交注册；验证码一次性使用、5 分钟有效、错 5 次作废、同一邮箱 60 秒内限发一次。
- 找回密码：登录页点「忘记密码？」展开 → 邮箱 + 重置验证码 + 新密码 → `POST /api/auth/forgot` 真重置 `password_hash`，旧密码立即失效。
- **未配置 SMTP（默认演示模式）**：页面上会直接显示「演示验证码：XXXXXX」和「一键填入」按钮，同时 Flask 控制台打印：

```text
[DEMO EMAIL CODE] to=xxx@example.com code=123456 (未配置 SMTP，演示模式)
```

- **配置真实 SMTP 发信**（QQ / 163 邮箱需先开启 SMTP 并使用授权码，不是登录密码）：
  1. 在工程目录新建 `data/smtp_config.json`（已加入 `.gitignore`，不要提交真实授权码；环境变量优先级高于该文件）：

```json
{
  "host": "smtp.qq.com",
  "port": 465,
  "user": "你的QQ邮箱@qq.com",
  "password": "你的SMTP授权码占位符",
  "from": "你的QQ邮箱@qq.com",
  "ssl": true
}
```

  2. 163 邮箱可用 `host: smtp.163.com`、`port: 465`、`ssl: true`。
  3. 也可以用环境变量 `SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS / SMTP_FROM` 覆盖。
  4. 配置后接口会真实发信，发送失败会返回明确错误、不假装成功；演示模式不再返回 `devCode`。
  5. 需要连续演示时可用环境变量 `DEMO_RELAX_RATE=1` 关闭 60 秒限流（默认开启限流并返回剩余秒数）。

### 2. 模拟短信验证码登录

- 登录页「短信登录」tab：输入手机号 → 点「获取验证码」→ 调 `POST /api/auth/send-sms-code` → 输入 6 位验证码 → `POST /api/auth/sms-login`；首次使用该手机号会自动创建买家账号（邮箱占位 `手机号@sms.demo.local`，昵称「手机用户+后 4 位」），已绑定则直接登录。
- 默认走**模拟短信通道**：控制台打印 `[DEMO SMS CODE] phone=... code=... (模拟短信通道，未真实发送)`，页面显示演示验证码与一键填入。
- 真实短信通道预留：`purrfeeder/mail.py` 的 `sms_sender(phone, code)` 函数接口与完整数据库流程已实现；阿里云/腾讯云短信 API 需要企业资质审核短信签名与模板，个人课程项目默认使用模拟通道，接入真实服务商时只需在 `sms_sender` 中替换发送实现。

## 四、模拟支付（微信 / 支付宝 API 模拟）

- **流程**：购物车选择「微信支付 / 支付宝支付」→ 提交订单（`orders.pay_status='unpaid'`、`status='待付款'`、状态日志「已提交订单，待支付」）→ 自动跳 `/cashier?order_no=...` → 自动 `POST /api/pay/prepay` 生成 `prepay_id` 与模拟二维码内容 → 点击「我已完成支付（模拟扫码成功）」→ 前端用 `prepay` 返回参数调用 `POST /api/pay/notify` → 服务端 HMAC-SHA256 验签 + 金额/预支付单号核对 + 原子条件更新 → 页面每 2 秒轮询 `GET /api/pay/status` 直到变为「支付成功」。
- **签名算法**：`PAY_NOTIFY_SECRET`（环境变量可覆盖，默认演示密钥 `purrfeeder_demo_pay_secret_2026`）对固定顺序字符串
  `prepay_id={prepay_id}&order_no={order_no}&amount={amount:.2f}&channel={channel}&timestamp={timestamp}`
  做 `HMAC-SHA256` 十六进制摘要；`notify` 用 `hmac.compare_digest` 校验，签名不符返回 400「签名验证失败」，不改数据库。金额与订单 `total` 相差超过 0.01 返回 400，预支付单号不匹配返回 400。
- **库存与销量口径**：wechat/alipay 下单时在同一事务里预扣 `products.stock`（商品 1 同步扣 `product_variants.stock`），下单不加销量、不核销优惠码；首次支付成功回调同事务 `products.sales += qty` 并核销优惠码 `used_count += 1`；重复 notify 返回 `{ok:true, firstPaid:false}`，不会重复加销量或核销优惠码。
- **取消订单**：未支付订单可在收银台或账户页取消（`POST /api/orders/<order_no>/cancel`），事务内把库存（含商品 1 规格库存）回补一次并记日志；已取消订单再次取消返回 `alreadyCancelled:true` 不重复回补；已支付订单不能直接取消，需走售后退款。
- **后台订单状态**：订单 Tab 为「全部 / 待付款 / 待发货 / 已发货 / 运输中 / 已签收」，另有一个独立维度的「售后 / 已退款」Tab（售后可与履约状态重叠，不计入左侧各状态数量之和，表尾会写明口径）；「待发货」只统计 `pay_status='paid'` 且未退款订单；未付款订单不能发货（接口返回 400「买家尚未付款，不能发货」）；订单详情显示支付状态、支付渠道与预支付单号。
- **物流一致性**：演示订单与发货弹窗按物流公司自动生成同格式单号（顺丰国际 `SF`+10 位数字、DHL 10 位数字、FedEx 12 位数字、UPS `1Z`+16 位、菜鸟直邮 `LP`+13 位）；`POST /api/admin/orders/<no>/ship` 会拦截「SF… 单号配 UPS」这类前缀与物流公司错配（400，`code=carrier_mismatch`），不传 `carrier` 时按单号格式自动识别；历史错配数据可用 `tools/repair_logistics.py [--apply]` 修复。订单详情「物流信息」包含内联 SVG 路线示意地图（发货仓 → 分拨中心 → 收货地，随履约阶段推进，无外网依赖）与最新在前的物流轨迹；演示订单的 24 位买家（姓名 / 邮箱 / 电话 / 城市 / 街道）互不重复，旧演示数据可用 `tools/diversify_demo_buyers.py [--apply]` 更新为新名单。
- **PayPal**：保留第一步的旧流程（下单即已支付、弹窗确认，不走收银台）。
- Paypal/旧流程订单的 `pay_channel` 记录所选渠道，`pay_status` 默认 `'paid'`，老订单迁移默认也是 `'paid'`。

## 五、后台功能（`/admin`，8 个面板全部落库）

| 面板 | 能做什么 | 主要落库接口 |
| --- | --- | --- |
| 数据看板 | 经营指标、近 7 日订单趋势、状态分布、转化漏斗、最新订单；累计订单/成交金额只算已支付且未取消未退款的订单，支付转化率=已支付访客数÷独立访客数（上限 100%），弃购率=1−支付访客÷发起结算访客，漏斗最后一格为「支付成功」 | `GET /api/admin/overview` |
| 商品管理 | 分类/状态筛选、搜索、分页；编辑名称/售价/划线价/库存/描述/标签/角标/上下架/品类/多图（最多 12 张，首图为主图）/热门推荐；快速补货 +50；全部补货；**品类管理**弹窗（新增/改名/排序/删除，非空品类拒绝删除） | `GET/PUT /api/admin/products`、`POST .../toggle`、`POST .../restock`、`GET/POST/PUT/DELETE /api/admin/categories` |
| 订单管理 | 状态 Tab（全部/待付款/待发货/已发货/运输中/已签收 + 独立维度「售后 / 已退款」）带角标、零计数 Tab 置灰；搜索、按下单时间倒序 + 分页（每页 10/20/50 条，表尾显示总数/当前区间/更新时间）；商品逐条展示、金额右对齐；详情时间线（含支付状态/预支付单号）与独立「物流信息」区（复制单号 + 路线示意地图 + 物流轨迹，地图为演示示意非实时 GPS）；详情不再重复显示买家邮箱（顶部已展示，收货人信息只保留姓名/电话/地址），订单列表表尾未筛选时不再重复显示相同总数；发货（选物流公司后按格式自动生成单号 + 格式提示 + 错配校验）、修改单号、推进状态、确认签收二次确认、勾选运输中订单批量签收、售后待审核/已通过直达审核页、导出 CSV（按当前筛选导出全部，不受分页影响）；8 秒轮询新订单；未付款订单不可发货 | `GET /api/admin/orders`（支持 `page`、`pageSize`）、`GET .../orders/<no>`、`POST .../ship`、`POST .../status` |
| 售后审核 | 待审核/已通过/已退款/已驳回 Tab、审核通过、驳回（必填备注）、确认退款（订单标记已退款、`pay_status='refunded'` 并只回补一次库存） | `GET /api/admin/returns`、`POST .../review`、`POST .../refund` |
| 优惠码 | 新建/编辑/删除/启用/停用、门槛/上限/过期时间；前台结算实时校验 | `GET/POST /api/admin/coupons`、`PUT/DELETE .../<code>`、`POST .../toggle` |
| 用户与订阅 | 用户列表（订单数、累计实付）、重置密码、禁用/启用、删除账号（保留历史订单）；订阅邮箱添加/去重/复制/退订 | `GET /api/admin/users`、`POST .../password`、`POST .../status`、`DELETE .../<uid>`、`GET/POST/DELETE /api/admin/subscribers` |
| 轮播与热销 | **轮播图管理**：列表（缩略图/标题/链接/排序/启停）、新增/编辑弹窗（从 `static/images` 下拉选图 + 手输路径 + 实时预览 + 裂图红字）、启用/停用、上移/下移、删除；**热门产品管理**：当前热销列表、上移/下移/输入排序号写 `hot_sort`、移出热门、下拉添加已上架商品（最多 8 个，超出提示先移除） | `GET/POST /api/admin/banners`、`PUT/DELETE /api/admin/banners/<id>`、`POST /api/admin/banners/reorder`、`GET /api/admin/hot-products`、`POST /api/admin/products/<id>/feature`、`POST /api/admin/products/<id>/hot-sort` |
| 评论管理 | 按商品/状态（全部/仅热门/显示中/已隐藏）/关键词筛选；表格显示评论人、商品、星级、内容、精选/可见标签；设为/取消精选、隐藏/恢复显示、删除（弹确认框） | `GET /api/admin/reviews`、`POST /api/admin/reviews/<rid>/feature`、`POST .../status`、`DELETE .../<rid>` |
| 演示工具 | 生成演示数据（24 笔订单、3 条售后、1169 条埋点）；重置业务数据（清空订单/售后/购物车/埋点/验证码/测试评论/测试轮播，恢复商品价格库存多图/热门、29→59 条种子评论、默认 1 条轮播、2 个优惠码、3 个品类，保留账号、订阅与管理员登录态） | `POST /api/admin/demo/seed`、`POST /api/admin/demo/reset` |

其它接口：`POST /api/auth/send-code`、`POST /api/auth/send-sms-code`、`POST /api/auth/register`、`POST /api/auth/forgot`、`POST /api/auth/sms-login`；`POST /api/products/<id>/reviews`、`POST /api/orders/<order_no>/cancel`；`POST /api/pay/prepay`、`POST /api/pay/notify`、`GET /api/pay/status`；`POST /api/admin/login`、`POST /api/admin/logout`、`GET /api/admin/me`。

## 六、首页轮播图、多图、多品类与评论

- **轮播图**：`banners` 表存标题/副标题/图片路径/跳转链接/排序/启停。首页只取 `enabled=1 ORDER BY sort_order ASC, id ASC`；**只有 1 条启用时**首页首屏与原静态视觉一致、不渲染箭头圆点；**多于 1 条**时渲染左右箭头、底部圆点、5 秒自动轮播（鼠标悬停暂停、点击后重置计时）并支持触摸滑动；点击轮播图片区跳转配置链接（仅允许 `/` 开头站内路径或 `http(s)`，防 `javascript:` XSS）。全部停用/删光时首页回退默认 `images/home-hero.jpg` 静态首屏，不白屏。
- **热门产品**：首页热销区严格按 `SELECT * FROM products WHERE is_featured = 1 AND on_shelf = 1 ORDER BY hot_sort ASC, id = 1 DESC, sales DESC`；后台取消热门或下架商品后前台立即不再展示。热销上限 8 个。
- **一商品多图**：`product_images` 表（按 `sort_order` 排，`products.img` 为第一张主图）；详情页主图下方渲染缩略图，点击切换主图并高亮当前图；商品 1 最后一张缩略图为视频入口。全新初始化会为每个只有 1 张图的商品补 2 张演示多图（幂等，旧库升级不重复插入）。
- **多品类**：`categories` 表（`slug PK, name, name_en, sort_order`）；后台「商品管理 → 品类管理」可增删改；商品编辑弹窗品类下拉从 `/api/admin/categories` 动态读取；非空品类拒绝删除并提示「该品类下还有 N 件商品，请先修改商品所属品类」。前台 `/products` 分类标签从 `categories` 动态渲染，访问 `/products?cat=<新slug>` 可筛到该品类商品（新品类无商品时显示空结果，不报错）。
- **评论**：`reviews.status`（`visible`/`hidden`），详情页只展示 `status='visible' ORDER BY is_featured DESC, id DESC`；买家登录后可在详情页底部发表评价（星级 1–5、内容 1–1000 字，作者取服务端 session 用户昵称，不信任前端传入），前端用 `textContent` 渲染防 XSS；首页「热门评论」区取 `is_featured=1 AND status='visible' AND on_shelf=1 ORDER BY id DESC LIMIT 6`，显示星级/评论人/内容/商品名链接；后台隐藏后详情与首页立即不再展示，设为精选并恢复后在详情置顶并上首页。

## 七、数据库与业务约定

- **18 张表**：`categories`、`products`、`product_images`、`product_variants`、`reviews`、`users`、`user_prefs`、`addresses`、`carts`、`cart_items`、`coupons`、`orders`、`order_items`、`returns`、`subscriptions`、`events`、`verification_codes`、`banners`。
- **第二步新增/扩展字段**：
  - `reviews.status`（默认 `visible`）
  - `orders.pay_status`（默认 `paid`）、`pay_channel`、`prepay_id`、`paid_at`
  - `verification_codes`（`target, channel, purpose, code, used, attempts, expires_at` 秒级整型时间，索引 `(target, channel, purpose, used)`）
  - `banners`（`title, subtitle, image, link_url, sort_order, enabled`）
- **幂等迁移**：`purrfeeder/db.py` 的 `ensure_migrations()` 在每次启动时执行 `CREATE TABLE IF NOT EXISTS` / `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`，老库平滑升级不丢数据；`schema.sql` 同步完整结构。
- **订单状态机**：`status_index` 0 已下单（待发货）→ 1 已发货 → 2 运输中 → 3 已签收；`status_logs_json` 记录每次状态变化。wechat/alipay 还有 `pay_status`：`unpaid` 待付款 → 首次支付回调原子更新为 `paid`（`status='已下单'`、写 `paid_at` 与日志）→ 售后退款成功后 `refunded`；取消未支付订单置 `status='已取消'` 并回补库存。
- **密码与会话**：Werkzeug scrypt 哈希入库，不保存明文；登录状态由 Flask 服务端签名 session Cookie 保持；接口不回传 `password_hash`。
- **优惠码**：`percent` 存减免百分比（`PURR10` 的 `10` 即 9 折，无门槛）；`fixed` 存立减金额（`WELCOME` 为 20）。
- **演示数据**：生成演示数据追加 24 笔订单（已支付）、3 条售后、1169 条埋点；重置业务数据 `TRUNCATE ... RESTART IDENTITY` 并恢复 29 个商品/多图/变体库存（45/60/80/120）/3 品类/59 条评论（29 条精选）/1 条默认轮播/2 个优惠码，清空验证码、测试评论、测试订单、售后、购物车与埋点，保留用户、订阅和管理员登录态。

## 八、测试说明

所有自动化测试使用独立测试库 `purrfeeder_test`（同一套便携 PostgreSQL 实例），不会动开发库 `purrfeeder`。

```powershell
# 1) 单元/接口测试（38 项）
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v

# 2) 前台浏览器端到端（Playwright + 本机 Edge，15 步，端口 5077）
.\.venv\Scripts\python.exe tests\e2e_browser.py

# 3) 后台浏览器端到端（12 步，端口 5078，截图默认写 test-artifacts/admin_shots）
$env:PF_SHOT_DIR = "D:\Users\xianyu\Desktop\期末材料\测试脚本\flask_admin_shots"
.\.venv\Scripts\python.exe tests\e2e_admin_browser.py

# 4) 第二步专项浏览器验收（14 步，端口 5079，截图默认写 期末材料\测试脚本\flask_step2_shots）
.\.venv\Scripts\python.exe tests\e2e_step2_browser.py
```

- `tests/test_app.py`（12 项）：原有前台接口/页面测试。
- `tests/test_markup.py`（3 项）：模板/静态资源引用与 id 审计。
- `tests/test_admin_api.py`（10 项）：第一步后台接口与业务回归。
- `tests/test_step2_features.py`（10 项）：验证码注册/找回/短信登录、后台权限边界、轮播 CRUD、热门排序与下架过滤、多图与品类、评论提交/隐藏/精选/删除、微信支付全链路防重（含伪造签名/篡改金额/重复 notify）、支付宝取消回补库存且不重复回补、demo reset、政策页文案。
- `tests/test_fix_regressions.py`（3 项）：价格统一两位小数、未付款/已取消/已退款不计入支付转化且多笔订单转化率≤100%、旧支付流程只在支付成功时写入一条 purchase 事件。
- `tests/e2e_fix_verify.py`：独立测试库 + 端口 5098 的浏览器实测（价格 $123.45 一致、未付/取消/2 笔支付/双访客/演示数据看板数值、截图写 `测试脚本\flask_fix_shots`）。
- `tests/evidence/`：第一步关键截图与 SQL 查库证据；第二步 27 张验收截图见 `D:\Users\xianyu\Desktop\期末材料\测试脚本\flask_step2_shots\`。

## 九、目录结构

```text
PurrFeeder_最终交付/
├── app.py                     # 启动入口（自动拉起便携 PostgreSQL）
├── start.bat                  # Windows 一键启动
├── requirements.txt           # Flask、psycopg（无新增第三方依赖；SMTP 只用标准库）
├── README.md                  # 本文件
├── 交付说明.md                 # 最终交付说明（完成度、实测结果、清理状态）
├── 第二步最终汇报.md           # PPT 8 条逐条对照、验收实测表、5 分钟演示剧本、报告替换文字
├── purrfeeder/
│   ├── __init__.py            # create_app、注册前台/后台/支付 Blueprint、PAY_NOTIFY_SECRET
│   ├── views.py               # 页面路由（含 /admin、/cashier）
│   ├── auth.py                # /api/auth/*（登录/验证码注册/找回密码/短信登录）
│   ├── mail.py                # SMTP 发信（标准库 smtplib）+ 演示模式 + 模拟短信 sms_sender
│   ├── pay.py                 # /api/pay/prepay、/notify、/status（HMAC-SHA256 验签与幂等）
│   ├── api.py                 # /api/* 前台业务接口（含发表评论、取消订单）
│   ├── admin_api.py           # /api/admin/* 商家后台接口（含轮播/热销/品类/评论管理）
│   ├── services.py            # 业务逻辑（库存预扣、支付状态、优惠码、评论过滤、多图）
│   ├── db.py                  # 数据库连接 + 幂等迁移 + 默认轮播/演示多图
│   ├── schema.sql             # 完整表结构（18 张表）
│   ├── seed_data.py           # 29 个商品、规格、59 条评价、优惠码、admin 账号
│   └── i18n.py
├── templates/                 # 前台 8 页 + admin.html（含 cashier.html）
├── static/
│   ├── css/                   # 原站样式 + 页面样式 + page-cashier.css 等
│   ├── js/                    # pf-store.js、pf-admin.js、page-login.js、page-cashier.js 等
│   └── images/
├── tests/                     # 单元/接口测试 + 三套浏览器 E2E + evidence 证据
├── tools/local_pg.py          # 便携 PostgreSQL 启动/停止/建库
└── data/                      # pgdata 数据目录 + pgruntime 便携运行时（gitignore）
```

## 十、模拟限制（答辩前心里有底）

1. **微信/支付宝支付是 API 模拟**：没有企业商户号与真实支付网关，`prepay` 返回本地生成的预支付参数与伪二维码内容，`notify` 由前端模拟第三方异步回调并走完整 HMAC-SHA256 验签、金额核对和幂等状态机；不会产生真实扣款。
2. **短信是模拟通道**：个人没有阿里云/腾讯云短信签名与企业资质，`send-sms-code` 走模拟通道并在页面/控制台显示验证码，接口与数据库落库流程完整。
3. **邮箱默认演示模式**：未配置 SMTP 时验证码显示在页面与控制台；配置 QQ/163 授权码后可真实发信（见第三节）。
4. **公网静态托管跑不了本工程**：原 `maozi.io` 只托管静态文件，不能运行 Flask + PostgreSQL；课堂演示需在本地双击 `start.bat` 启动服务端，原静态版保留作展示。