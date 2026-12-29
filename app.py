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

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)