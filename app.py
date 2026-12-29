from __future__ import annotations

import os

if not (os.environ.get("DATABASE_URL") or os.environ.get("PURRFEEDER_DATABASE_URL")):
    from tools.local_pg import ensure_local_postgres

    _local_url = ensure_local_postgres()
    if _local_url:
        os.environ["DATABASE_URL"] = _local_url
    else:
        raise RuntimeError(
            "未检测到本地 PostgreSQL 运行环境，请设置 DATABASE_URL，"
            "例如 postgresql://postgres:密码@127.0.0.1:5432/purrfeeder"
        )

from purrfeeder import create_app

HOST = os.environ.get("HOST", "127.0.0.1")
if HOST not in ("127.0.0.1", "localhost", "::1"):
    for _env_name in ("PURRFEEDER_SECRET", "PAY_NOTIFY_SECRET"):
        _value = (os.environ.get(_env_name) or "").strip()
        if len(_value) < 32:
            raise RuntimeError(
                f"监听非本机地址（HOST={HOST}）时，必须通过环境变量显式设置长度至少 32 位的 {_env_name}，"
                "防止使用默认/空密钥暴露会话与支付回调验签。"
            )

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=HOST, port=port, debug=debug)