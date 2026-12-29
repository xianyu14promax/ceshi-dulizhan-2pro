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


def ensure_demo_multi_images(db: PgConnection) -> int:
    """第二步：迁移旧库时给只有 1 张图的商品补 2 张演示多图（幂等、不重复插入）。"""
    added = 0
    cur = db.execute(
        """INSERT INTO product_images(product_id, url, alt, sort_order)
           SELECT p.id, 'images/detail-cutaway.png', p.name || ' 结构细节图', 2
           FROM products p
           WHERE (SELECT COUNT(*) FROM product_images pi WHERE pi.product_id = p.id) < 2"""
    )
    added += cur.rowcount or 0
    cur = db.execute(
        """INSERT INTO product_images(product_id, url, alt, sort_order)
           SELECT p.id, 'images/detail-demo.png', p.name || ' 功能演示图', 3
           FROM products p
           WHERE (SELECT COUNT(*) FROM product_images pi WHERE pi.product_id = p.id) < 3"""
    )
    added += cur.rowcount or 0
    return added


def ensure_migrations(db: PgConnection | None = None) -> None:
    own = db is None
    if own:
        db = get_db()
    for stmt in MIGRATIONS:
        db.execute(stmt)
    ensure_default_banner(db)
    if db.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]:
        ensure_demo_multi_images(db)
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
    ensure_demo_multi_images(db)
    backfill_i18n_columns(db)
    db.commit()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create/seed the PostgreSQL database."""
        init_db()
        print("Initialized the PostgreSQL database.")