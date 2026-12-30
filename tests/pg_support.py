"""Shared PostgreSQL test helpers."""
from __future__ import annotations

import os
from urllib.parse import urlsplit, urlunsplit

import psycopg

from tools.local_pg import ensure_database, ensure_local_postgres, local_database_url

TEST_DB_NAME = "purrfeeder_test"

# 自动化测试一律走邮箱演示模式（devCode 直接返回），不读取本机 data/smtp_config.json，避免真实发信。
# 用直接赋值而非 setdefault：即使外部环境预置了空值/其他值也必须强制覆盖。
os.environ["PF_MAIL_FORCE_DEMO"] = "1"


def test_database_url() -> str:
    url = (
        os.environ.get("TEST_DATABASE_URL")
        or os.environ.get("PURRFEEDER_TEST_DATABASE_URL")
        or ""
    ).strip()
    if not url:
        ensure_local_postgres()
        ensure_database(TEST_DB_NAME)
        url = local_database_url(TEST_DB_NAME)
    parts = urlsplit(url)
    dbname = parts.path.lstrip("/").lower()
    if "test" not in dbname:
        raise RuntimeError(
            f"Refusing to run destructive tests against non-test database: {dbname!r}"
        )
    return url


def reset_database(url: str) -> None:
    """Drop and recreate the public schema of a dedicated test database."""
    parts = urlsplit(url)
    dbname = parts.path.lstrip("/").lower()
    if "test" not in dbname:
        raise RuntimeError(f"Refusing to reset non-test database: {dbname!r}")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")


def database_url_with_name(url: str, dbname: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, "/" + dbname, parts.query, parts.fragment))