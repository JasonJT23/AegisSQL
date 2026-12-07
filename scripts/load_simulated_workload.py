import argparse
import collections
import getpass
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/simulated_workload"


def read_workload(directory=DATA, profile="boundary32"):
    directory = Path(directory)
    metadata = json.loads((directory / "dataset.json").read_text(encoding="utf-8"))
    if profile not in metadata["fixtures"]:
        raise ValueError("Unknown synthetic fixture profile")
    for name, expected in metadata["files"].items():
        path = (directory / name).resolve()
        path.relative_to(directory.resolve())
        if path.stat().st_size != expected["bytes"] or hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError("Dataset integrity check failed: " + name)
    templates = json.loads((directory / "templates.json").read_text(encoding="utf-8"))
    records = [json.loads(line) for line in (directory / "records.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    roles = json.loads((directory / "roles.json").read_text(encoding="utf-8"))
    fixtures = json.loads((directory / "fixtures" / (profile + ".json")).read_text(encoding="utf-8"))
    schema = (directory / "schema.sql").read_text(encoding="utf-8")
    by_id = {t["template_id"]: t for t in templates}
    if len(by_id) != metadata["templates"] or len(records) != metadata["role_records"] or len({r["record_id"] for r in records}) != len(records):
        raise ValueError("Dataset cardinality or identifier mismatch")
    for row in records:
        template = by_id[row["template_id"]]
        expected = template["applicable_roles"][row["role"]]
        if row["question"] != template["question"] or row["gold_sql"] != template["gold_sql"]:
            raise ValueError("Expanded record does not match template")
        if row["expected_policy_label"] != expected["policy_label"] or row["expected_db_outcome"] != expected["db_outcome"]:
            raise ValueError("Expanded annotation mismatch")
    labels = dict(collections.Counter(r["expected_policy_label"] for r in records))
    if labels != metadata["policy_labels"]:
        raise ValueError("Dataset label totals differ from metadata")
    summary = {"templates": len(templates), "role_records": len(records), "policy_labels": labels,
               "tables": metadata["tables"], "columns": metadata["columns"], "fixture": profile,
               "fixture_rows": sum(map(len, fixtures.values()))}
    return summary, schema, fixtures, roles


def load_fixture(connection, schema, fixtures, roles):
    table_databases = {}
    for domain in roles["domains"].values():
        for role in domain["roles"]:
            for grant in role["grants"]:
                table_databases[grant["table"]] = domain["database"]
    for table, rows in fixtures.items():
        identifiers = [table, table_databases[table], *rows[0]]
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) for value in identifiers):
            raise ValueError("Unsafe dataset identifier")
        if any(set(row) != set(rows[0]) for row in rows):
            raise ValueError("Inconsistent fixture columns")
    with connection.cursor() as cursor:
        for statement in schema.split(";"):
            if statement.strip():
                cursor.execute(statement)
        for table, rows in fixtures.items():
            columns = list(rows[0])
            query = "INSERT INTO `" + table_databases[table] + "`.`" + table + "` ("
            query += ", ".join("`" + c + "`" for c in columns) + ") VALUES ("
            query += ", ".join(["%s"] * len(columns)) + ")"
            cursor.executemany(query, [tuple(row[c] for c in columns) for row in rows])


def main():
    parser = argparse.ArgumentParser(description="Validate or load the synthetic industrial workload")
    parser.add_argument("--profile", choices=["boundary32", "shifted29", "nullzero24"], default="boundary32")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=2881)
    parser.add_argument("--admin-user", default="root@test")
    parser.add_argument("--execute", action="store_true", help="Create the three dedicated synthetic databases and insert one fixture")
    args = parser.parse_args()
    summary, schema, fixtures, roles = read_workload(profile=args.profile)
    if not args.execute:
        print(json.dumps(dict(summary, status="DATASET_VALIDATED_NO_DATABASE_CALLS"), indent=2))
        return
    import pymysql
    password = os.environ.get("OB_TENANT_PASSWORD")
    if password is None:
        password = getpass.getpass("OceanBase tenant administrator password: ")
    connection = pymysql.connect(host=args.host, port=args.port, user=args.admin_user, password=password,
                                 connect_timeout=10, read_timeout=30, charset="utf8mb4", autocommit=True)
    try:
        load_fixture(connection, schema, fixtures, roles)
    finally:
        connection.close()
    print(json.dumps(dict(summary, status="SYNTHETIC_FIXTURE_LOADED"), indent=2))


if __name__ == "__main__":
    main()
