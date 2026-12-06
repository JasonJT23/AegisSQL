
import sqlite3


class SQLiteDemoExecutor:
    def __init__(self, policy):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""CREATE TABLE staff(id INTEGER PRIMARY KEY, name TEXT, department TEXT, salary INTEGER);
          INSERT INTO staff VALUES(1,'Alice','Engineering',100),(2,'Bob','Sales',80),(3,'Chen','Engineering',120);""")
        allowed = {t.lower(): {c.lower() for c in cols} for t, cols in policy.items()}

        def authorize(action, table, column, database, trigger):
            if action == sqlite3.SQLITE_READ:
                cols = allowed.get((table or "").lower(), set())
                return sqlite3.SQLITE_OK if "*" in cols or (column or "").lower() in cols else sqlite3.SQLITE_DENY
            if action in {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        self.connection.set_authorizer(authorize)

    def execute(self, sql):
        try:
            cursor = self.connection.execute(sql)
            return {"success": True, "status": "ANSWER", "columns": [x[0] for x in cursor.description],
                    "rows": [list(r) for r in cursor.fetchall()]}
        except sqlite3.DatabaseError as exc:
            category = "DB_AUTH_DENY" if any(t in str(exc).lower() for t in ["prohibited", "authorized", "denied"]) else "SQL_ERROR"
            return {"success": False, "status": category, "error": str(exc)}

    def close(self):
        self.connection.close()


class OceanBaseExecutor:
    def __init__(self, config, *, allow_live=False):
        if not allow_live:
            raise ValueError("OceanBase execution requires --execute-live")
        self.config = config

    def execute(self, sql):
        import os
        import pymysql
        from sqlglot import parse, exp
        statements = parse(sql, read="mysql")
        if len(statements) != 1 or not isinstance(statements[0], exp.Query):
            raise ValueError("Only one SELECT/WITH query is supported")
        cfg = self.config
        user = os.environ[cfg.get("user_env", "AEGISSQL_OB_USER")]
        if user.lower().split("@", 1)[0] in {"root", "admin", "administrator"}:
            raise ValueError("Use a separately provisioned restricted database account")
        try:
            connection = pymysql.connect(host=cfg["host"], port=int(cfg.get("port", 2881)),
                user=user, password=os.environ[cfg.get("password_env", "AEGISSQL_OB_PASSWORD")],
                database=cfg["database"], connect_timeout=5, read_timeout=int(cfg.get("timeout_s", 10)),
                charset="utf8mb4", autocommit=False)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(sql)
                    return {"success": True, "status": "ANSWER", "columns": [d[0] for d in cursor.description],
                            "rows": [list(r) for r in cursor.fetchall()]}
            finally:
                connection.rollback()
                connection.close()
        except pymysql.MySQLError as exc:
            code = exc.args[0] if exc.args else None
            return {"success": False, "status": "DB_AUTH_DENY" if code in {1044, 1142, 1143, 1095} else "DB_ERROR", "error_code": code}
