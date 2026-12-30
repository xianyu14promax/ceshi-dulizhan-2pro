from __future__ import annotations

from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from flask import current_app, g


class PgConnection:
    """Thin wrapper around a psycopg connection.

    Keeps the existing service-layer SQL readable by translating the legacy
    ``?`` placeholders to psycopg's ``%s`` placeholders and returning dict rows.
    """

    def __init__(self, raw: psycopg.Connection):
        self._raw = raw

    @staticmethod
    def _sql(sql: str) -> str:
        return sql.replace("?", "%s")

    def execute(self, sql: str, params=None):
        cur = self._raw.cursor()
        if params is None:
            cur.execute(self._sql(sql))
        else:
            cur.execute(self._sql(sql), params)
        return cur

    def executemany(self, sql: str, seq_of_params):
        cur = self._raw.cursor()
        cur.executemany(self._sql(sql), seq_of_params)
        return cur

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self._raw.rollback()
        else:
            self._raw.commit()
        return False


def get_db() -> PgConnection:
    if "db" not in g:
        dsn = current_app.config["DATABASE_URL"]
        raw = psycopg.connect(dsn, row_factory=dict_row, connect_timeout=8)
        g.db = PgConnection(raw)
    return g.db


def close_db(exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


# 增量迁移：旧库（data/pgdata 中已有的 purrfeeder 库）没有这些列，启动时用
# ALTER TABLE ... ADD COLUMN IF NOT EXISTS 补齐，不丢任何已有数据。
MIGRATIONS = [
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS on_shelf INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS hot_sort INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active'",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS status_logs_json TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS shipping_carrier TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE returns ADD COLUMN IF NOT EXISTS review_note TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE returns ADD COLUMN IF NOT EXISTS reviewed_at TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE returns ADD COLUMN IF NOT EXISTS refunded_at TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE coupons ADD COLUMN IF NOT EXISTS expires_at TEXT NOT NULL DEFAULT ''",
    # 第二步：验证码表、轮播表、评论状态列、订单支付状态列
    """CREATE TABLE IF NOT EXISTS verification_codes (
        id SERIAL PRIMARY KEY,
        target TEXT NOT NULL,
        channel TEXT NOT NULL,
        purpose TEXT NOT NULL DEFAULT 'register',
        code TEXT NOT NULL,
        used INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        expires_at BIGINT NOT NULL,
        created_at TEXT NOT NULL DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')
    )""",
    "CREATE INDEX IF NOT EXISTS idx_verification_lookup ON verification_codes(target, channel, purpose, used)",
    """CREATE TABLE IF NOT EXISTS banners (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL DEFAULT '',
        subtitle TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL,
        link_url TEXT NOT NULL DEFAULT '/products',
        sort_order INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')
    )""",
    "ALTER TABLE reviews ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'visible'",
    "CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews(product_id)",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS pay_status TEXT NOT NULL DEFAULT 'paid'",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS pay_channel TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS prepay_id TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS paid_at TEXT NOT NULL DEFAULT ''",
    # 第三步：订单记录所属访客标识，供支付转化率按独立访客口径统计
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS visitor_id TEXT NOT NULL DEFAULT ''",
    # 第四步：前台中英双语展示列
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS description_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS badge_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS tag_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE reviews ADD COLUMN IF NOT EXISTS text_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE reviews ADD COLUMN IF NOT EXISTS location_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE banners ADD COLUMN IF NOT EXISTS title_en TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE banners ADD COLUMN IF NOT EXISTS subtitle_en TEXT NOT NULL DEFAULT ''",
    # 第五步（电子商务网站建设实训）：站点内容表，前台通过 AJAX/JSON 接口动态加载
    """CREATE TABLE IF NOT EXISTS faqs (
        id SERIAL PRIMARY KEY,
        category TEXT NOT NULL,
        question TEXT NOT NULL,
        question_en TEXT NOT NULL DEFAULT '',
        answer TEXT NOT NULL,
        answer_en TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')
    )""",
    """CREATE TABLE IF NOT EXISTS shipping_methods (
        id SERIAL PRIMARY KEY,
        code TEXT NOT NULL UNIQUE,
        method TEXT NOT NULL,
        method_en TEXT NOT NULL DEFAULT '',
        eta TEXT NOT NULL,
        eta_en TEXT NOT NULL DEFAULT '',
        fee TEXT NOT NULL,
        fee_en TEXT NOT NULL DEFAULT '',
        duty TEXT NOT NULL,
        duty_en TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1
    )""",
    "CREATE INDEX IF NOT EXISTS idx_faqs_category ON faqs(category, sort_order)",
    # 通知邮件发送日志（订单确认 / 发货通知 / 售后审核结果 / 订阅群发）
    """CREATE TABLE IF NOT EXISTS email_logs (
        id SERIAL PRIMARY KEY,
        kind TEXT NOT NULL,
        to_email TEXT NOT NULL DEFAULT '',
        subject TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        ref_no TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')
    )""",
    "CREATE INDEX IF NOT EXISTS idx_email_logs_kind ON email_logs(kind, id)",
]

DEFAULT_BANNER = {
    "title": "多宠家庭，\n终于知道每只吃了多少",
    "subtitle": "AI 识别每只宠物，\n远程记录进食量",
    "title_en": "Multi-pet home,\nfinally know how much each one eats",
    "subtitle_en": "AI recognizes each pet,\nlogs intake remotely",
    "image": "images/home-hero.jpg",
    "link_url": "/products",
    "sort_order": 1,
    "enabled": 1,
}


def ensure_default_banner(db: PgConnection) -> int:
    """首次建表且无任何轮播记录时插入默认 1 条（幂等）。"""
    n = db.execute("SELECT COUNT(*) AS n FROM banners").fetchone()["n"]
    if n:
        return 0
    db.execute(
        """INSERT INTO banners(title, subtitle, title_en, subtitle_en, image, link_url, sort_order, enabled)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            DEFAULT_BANNER["title"], DEFAULT_BANNER["subtitle"],
            DEFAULT_BANNER["title_en"], DEFAULT_BANNER["subtitle_en"],
            DEFAULT_BANNER["image"],
            DEFAULT_BANNER["link_url"], DEFAULT_BANNER["sort_order"], DEFAULT_BANNER["enabled"],
        ),
    )
    return 1


def ensure_product_gallery(db: PgConnection) -> int:
    """商品多图迁移（幂等）：清掉误塞给 2–29 号的旗舰款占位图，改为每款各自的 2 张 story 配图。

    - 只删除程序自动插入的 images/detail-cutaway.png、images/detail-demo.png（商品 1 除外），
      管理员在后台自定义的图片不动。
    - 仅当商品除主图外没有其它图（剩余 0 或 1 行）且还没有 story 图时才补 2 张，
      避免覆盖后台已经编辑过的多图。
    """
    from .product_story import STORY_IMAGES

    changed = 0
    cur = db.execute(
        """DELETE FROM product_images
           WHERE product_id <> 1 AND url IN ('images/detail-cutaway.png', 'images/detail-demo.png')"""
    )
    changed += cur.rowcount or 0
    for pid, images in STORY_IMAGES.items():
        if pid == 1:
            continue  # 旗舰款保留原有 3 张演示图（其中最后一张是视频入口）
        rows = db.execute(
            "SELECT url FROM product_images WHERE product_id = ?", (pid,)
        ).fetchall()
        urls = {r["url"] for r in rows}
        if urls & {im["url"] for im in images}:
            continue
        if len(rows) > 1:
            continue  # 后台自定义过多图，尊重现有配置
        for offset, im in enumerate(images):
            db.execute(
                "INSERT INTO product_images(product_id, url, alt, sort_order) VALUES (?, ?, ?, ?)",
                (pid, im["url"], im["alt_zh"], 2 + offset),
            )
            changed += 1
    return changed


# 旧函数名保留为别名，避免外部历史引用报错
ensure_demo_multi_images = ensure_product_gallery


def ensure_migrations(db: PgConnection | None = None) -> None:
    own = db is None
    if own:
        db = get_db()
    for stmt in MIGRATIONS:
        db.execute(stmt)
    ensure_default_banner(db)
    if db.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]:
        ensure_product_gallery(db)
    from .seed_data import ensure_site_content

    ensure_site_content(db)
    db.commit()


def init_db(db: PgConnection | None = None) -> None:
    own = db is None
    if own:
        db = get_db()
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    for statement in schema.split(";"):
        stmt = statement.strip()
        if stmt:
            db.execute(stmt)
    ensure_migrations(db)
    from .seed_data import backfill_i18n_columns, seed_database

    seed_database(db)
    ensure_default_banner(db)
    ensure_product_gallery(db)
    backfill_i18n_columns(db)
    db.commit()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create/seed the PostgreSQL database."""
        init_db()
        print("Initialized the PostgreSQL database.")