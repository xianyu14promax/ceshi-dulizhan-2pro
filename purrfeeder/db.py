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
]


def ensure_migrations(db: PgConnection | None = None) -> None:
    own = db is None
    if own:
        db = get_db()
    for stmt in MIGRATIONS:
        db.execute(stmt)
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
    from .seed_data import seed_database

    seed_database(db)
    db.commit()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create/seed the PostgreSQL database."""
        init_db()
        print("Initialized the PostgreSQL database.")