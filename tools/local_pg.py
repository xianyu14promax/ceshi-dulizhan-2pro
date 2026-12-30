"""Start/stop the bundled portable PostgreSQL runtime on Windows.

The runtime binaries live in ``data/pgruntime`` (ignored by git) and the data
cluster lives in ``data/pgdata``.  When ``DATABASE_URL`` is not configured the
Flask app uses these helpers to boot a real local PostgreSQL server on
127.0.0.1:55432, so no system-wide PostgreSQL service or Docker is required.
"""
from __future__ import annotations

import argparse
import atexit
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "data" / "pgruntime"
BIN_DIR = RUNTIME_DIR / "bin"
PGDATA = ROOT / "data" / "pgdata"
LOG_FILE = ROOT / "data" / "pg.log"

HOST = os.environ.get("PURRFEEDER_PG_HOST", "127.0.0.1")
PORT = int(os.environ.get("PURRFEEDER_PG_PORT", "55432"))
USER = "postgres"
DEFAULT_DB = "purrfeeder"

_started_here = False
_atexit_registered = False


def _exe(name: str) -> str:
    suffix = ".exe" if os.name == "nt" else ""
    return str(BIN_DIR / (name + suffix))


def runtime_available() -> bool:
    return Path(_exe("postgres")).exists() and Path(_exe("pg_ctl")).exists()


def _run(args: list[str], *, timeout: int = 60, check: bool = False):
    # Use temp files rather than pipes: on Windows, pg_ctl's detached postgres
    # child can inherit pipe handles and keep subprocess.run from returning.
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out, \
            tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
        r = subprocess.run(
            args,
            stdout=out,
            stderr=err,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            check=check,
        )
        out.seek(0)
        err.seek(0)
        from types import SimpleNamespace
        return SimpleNamespace(returncode=r.returncode, stdout=out.read(), stderr=err.read())


def is_running() -> bool:
    if not runtime_available():
        return False
    try:
        r = _run([_exe("pg_isready"), "-h", HOST, "-p", str(PORT), "-U", USER, "-d", "postgres"], timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def _stop_on_exit() -> None:
    if _started_here and os.environ.get("PURRFEEDER_KEEP_PG") != "1":
        stop_local_postgres()


def _register_atexit() -> None:
    global _atexit_registered
    if not _atexit_registered:
        atexit.register(_stop_on_exit)
        _atexit_registered = True


def ensure_database(dbname: str) -> None:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", dbname):
        raise ValueError(f"Invalid PostgreSQL database name: {dbname}")
    check = _run([
        _exe("psql"), "-h", HOST, "-p", str(PORT), "-U", USER, "-d", "postgres", "-w",
        "-tAc", f"SELECT 1 FROM pg_database WHERE datname = '{dbname}'",
    ], timeout=20)
    if check.returncode != 0:
        raise RuntimeError(f"Failed to query PostgreSQL databases: {check.stderr}")
    if check.stdout.strip() != "1":
        r = _run([_exe("createdb"), "-h", HOST, "-p", str(PORT), "-U", USER, "-w", dbname], timeout=30)
        if r.returncode != 0 and "already exists" not in (r.stderr or ""):
            raise RuntimeError(f"Failed to create database {dbname}: {r.stderr}")


def local_database_url(dbname: str = DEFAULT_DB) -> str:
    return f"postgresql://{USER}@{HOST}:{PORT}/{dbname}"


def _initdb_via_ascii_copy() -> None:
    """Windows 兜底：便携版 PostgreSQL 放在中文路径下时，initdb 的 post-bootstrap 阶段
    会因命令行编码问题失败（invalid byte sequence for encoding "UTF8"）。
    这里把运行时临时复制到纯 ASCII 目录完成初始化，再把生成好的数据目录搬回 PGDATA。"""
    import shutil

    base_dir = None
    for cand in (os.environ.get("TEMP"), os.environ.get("TMP"), r"C:\Windows\Temp"):
        if cand and str(cand).isascii() and Path(cand).is_dir():
            base_dir = Path(cand)
            break
    if base_dir is None:
        raise RuntimeError("initdb 失败：未找到可用的纯 ASCII 临时目录")
    work = base_dir / ("pfpg_boot_" + str(int(time.time() * 1000)))
    try:
        rt_copy = work / "pgruntime"
        shutil.copytree(RUNTIME_DIR, rt_copy)
        data_tmp = work / "pgdata"
        suffix = ".exe" if os.name == "nt" else ""
        r = _run([
            str(rt_copy / "bin" / ("initdb" + suffix)), "-D", str(data_tmp), "-U", USER,
            "--auth=trust", "--auth-local=trust", "--encoding=UTF8",
        ], timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"initdb failed:\n{r.stdout}\n{r.stderr}")
        if PGDATA.exists():
            shutil.rmtree(PGDATA)
        shutil.copytree(data_tmp, PGDATA)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def ensure_local_postgres(dbname: str = DEFAULT_DB) -> str | None:
    """Start the bundled PostgreSQL if needed and return its connection URL.

    Returns ``None`` when the portable runtime binaries are absent.
    """
    global _started_here
    if not runtime_available():
        return None
    Path(PGDATA).parent.mkdir(parents=True, exist_ok=True)
    if not (PGDATA / "PG_VERSION").exists():
        r = _run([
            _exe("initdb"), "-D", str(PGDATA), "-U", USER,
            "--auth=trust", "--auth-local=trust", "--encoding=UTF8",
        ], timeout=120)
        if r.returncode != 0:
            if not str(BIN_DIR).isascii():
                _initdb_via_ascii_copy()
            else:
                raise RuntimeError(f"initdb failed:\n{r.stdout}\n{r.stderr}")
    if not is_running():
        r = _run([
            _exe("pg_ctl"), "-D", str(PGDATA),
            "-o", f"-h {HOST} -p {PORT}",
            "-l", str(LOG_FILE), "-w", "start",
        ], timeout=60)
        if r.returncode != 0 and not is_running():
            log_tail = ""
            if LOG_FILE.exists():
                log_tail = "\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-20:])
            raise RuntimeError(f"pg_ctl start failed:\n{r.stdout}\n{r.stderr}\n{log_tail}")
        _started_here = True
        _register_atexit()
    deadline = time.time() + 15
    while not is_running():
        if time.time() > deadline:
            raise RuntimeError("PostgreSQL did not become ready in time")
        time.sleep(0.3)
    ensure_database(dbname)
    return local_database_url(dbname)


def stop_local_postgres() -> None:
    if not runtime_available() or not (PGDATA / "PG_VERSION").exists():
        return
    if not is_running():
        return
    _run([_exe("pg_ctl"), "-D", str(PGDATA), "-m", "fast", "-w", "stop"], timeout=30)


def main(argv: list[str] | None = None) -> int:
    global _started_here
    parser = argparse.ArgumentParser(description="PurrFeeder local PostgreSQL helper")
    parser.add_argument("action", choices=["start", "stop", "status", "url"])
    args = parser.parse_args(argv)
    if not runtime_available():
        print(f"PostgreSQL runtime not found at {BIN_DIR}", file=sys.stderr)
        print("Set DATABASE_URL to an external PostgreSQL or restore data/pgruntime.", file=sys.stderr)
        return 1
    if args.action == "start":
        url = ensure_local_postgres()
        _started_here = False  # CLI start keeps the server running
        print(url)
        return 0
    if args.action == "stop":
        stop_local_postgres()
        print("stopped")
        return 0
    if args.action == "status":
        print("running" if is_running() else "stopped")
        return 0 if is_running() else 3
    print(local_database_url())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())