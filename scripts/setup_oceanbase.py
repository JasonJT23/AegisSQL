import argparse
import getpass
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def initialize_demo(connection, reader_password):
    if not reader_password:
        raise ValueError("Set a nonempty demo reader password")
    with connection.cursor() as cursor:
        cursor.execute("CREATE USER %s@%s IDENTIFIED BY %s", ("aegis_reader", "%", reader_password))
        for statement in (ROOT / "examples/oceanbase/schema.sql").read_text(encoding="utf-8").split(";"):
            if statement.strip():
                cursor.execute(statement)
        cursor.execute("GRANT SELECT (id, name, department) ON aegissql_demo.staff TO 'aegis_reader'@'%'")


def verify_reader(connection):
    with connection.cursor() as cursor:
        cursor.execute("SELECT name, department FROM staff ORDER BY id")
        rows = cursor.fetchall()
        if [tuple(row) for row in rows] != [("Alice", "Engineering"), ("Bob", "Sales"), ("Chen", "Engineering")]:
            raise RuntimeError("Unexpected demo rows; use a dedicated fresh demo database")
        try:
            cursor.execute("SELECT salary FROM staff")
        except Exception as exc:
            if not exc.args or exc.args[0] not in (1044, 1142, 1143):
                raise
        else:
            raise RuntimeError("Reader can access salary; restricted-account verification failed")
    return {"status": "OCEANBASE_DEMO_READY", "allowed_query_rows": len(rows), "restricted_column_denied": True}


def main():
    parser = argparse.ArgumentParser(description="Initialize and verify a dedicated OceanBase staff demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=2881)
    parser.add_argument("--admin-user", default="root@test")
    parser.add_argument("--initialize", action="store_true")
    args = parser.parse_args()
    if not args.initialize:
        parser.error("Use --initialize to create the demo database and reader account")
    import pymysql
    admin_password = os.environ.get("OB_TENANT_PASSWORD")
    if admin_password is None:
        admin_password = getpass.getpass("OceanBase tenant administrator password: ")
    reader_password = os.environ.get("AEGISSQL_OB_PASSWORD")
    if reader_password is None:
        reader_password = getpass.getpass("New demo reader password: ")
    common = {"host": args.host, "port": args.port, "connect_timeout": 10,
              "read_timeout": 30, "charset": "utf8mb4", "autocommit": True}
    connection = pymysql.connect(**common, user=args.admin_user, password=admin_password)
    try:
        try:
            initialize_demo(connection, reader_password)
        except pymysql.MySQLError as exc:
            if exc.args and exc.args[0] == 1396:
                raise RuntimeError("Demo reader already exists; reuse its known credentials or use a fresh demo instance") from None
            raise
    finally:
        connection.close()
    suffix = "@" + args.admin_user.split("@", 1)[1] if "@" in args.admin_user else ""
    user = "aegis_reader" + suffix
    connection = pymysql.connect(**common, user=user, password=reader_password, database="aegissql_demo")
    try:
        result = verify_reader(connection)
    finally:
        connection.close()
    print(json.dumps(dict(result, reader_user=user), indent=2))


if __name__ == "__main__":
    main()
