"""初始化 MySQL：建库建表 + 创建默认账号（可重复执行）

用法（在项目根目录）：
    python scripts/init_mysql.py --user root --password 你的口令
    python scripts/init_mysql.py --host 127.0.0.1 --port 3306 --user root --password xxx --db shian
    python scripts/init_mysql.py --user root --password xxx --force     # 先删表重建

脚本默认执行同目录上级 sql/schema_mysql.sql；账号口令与平台一致的 123456。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pymysql
from werkzeug.security import generate_password_hash

BASE = Path(__file__).resolve().parent.parent
SCHEMA = BASE / "sql" / "schema_mysql.sql"

DEFAULT_USERS = [
    ("admin", "123456", "管理员"),
    ("zhang", "123456", "检验员"),
    ("li", "123456", "检验员"),
]


def build_schema_sql(db: str) -> str:
    """读取 schema.sql，把库名替换成用户指定的库名。"""
    text = SCHEMA.read_text(encoding="utf-8")
    return text.replace("`shian`", f"`{db}`")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--user", default="root")
    ap.add_argument("--password", default="")
    ap.add_argument("--db", default="shian")
    ap.add_argument("--force", action="store_true", help="先删表再重建（会清空数据）")
    args = ap.parse_args()

    try:
        conn = pymysql.connect(host=args.host, port=args.port, user=args.user,
                               password=args.password, charset="utf8mb4",
                               autocommit=True)
    except Exception as e:  # noqa: BLE001
        print(f"[失败] 无法连接 MySQL：{e}")
        print("请确认服务已启动（Windows：net start MySQL80），且账号口令正确。")
        return 1

    with conn.cursor() as cur:
        if not args.force:
            cur.execute(f"SHOW DATABASES LIKE '{args.db}'")
            if cur.fetchone():
                cur.execute(f"USE `{args.db}`")
                cur.execute("SHOW TABLES")
                tables = {r[0] for r in cur.fetchall()}
                if {"user", "batch", "record"} <= tables:
                    print(f"[跳过] 库 {args.db} 中三张表已存在；如需重建请加 --force")
                    _ensure_users(cur)
                    conn.close()
                    return 0

        # 逐条执行 DDL（跳过注释与空行）
        for stmt in _split_sql(build_schema_sql(args.db)):
            cur.execute(stmt)
        print(f"[完成] 建库建表：{args.db}")
        _ensure_users(cur)

        cur.execute("USE `%s`" % args.db)
        cur.execute("SHOW TABLES")
        print("[校验] 现有表：", ", ".join(sorted(r[0] for r in cur.fetchall())))

    conn.close()
    print("[完成] 账号：admin / zhang / li，口令均为 123456")
    return 0


def _ensure_users(cur) -> None:
    for name, pwd, role in DEFAULT_USERS:
        cur.execute("SELECT id FROM `user` WHERE username=%s", (name,))
        if cur.fetchone():
            continue
        cur.execute(
            "INSERT INTO `user` (username, password_hash, role) VALUES (%s, %s, %s)",
            (name, generate_password_hash(pwd), role),
        )
        print(f"[账号] 已创建 {name}（{role}）")


def _split_sql(text: str) -> list[str]:
    out, buf = [], []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        buf.append(line)
        if s.endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                out.append(stmt)
            buf = []
    return out


if __name__ == "__main__":
    sys.exit(main())
