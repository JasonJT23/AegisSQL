import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("load_simulated_workload", ROOT / "scripts/load_simulated_workload.py")
workload = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workload)


class Cursor:
    def __init__(self):
        self.statements = []
        self.batches = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement):
        self.statements.append(statement)

    def executemany(self, statement, rows):
        self.batches.append((statement, rows))


class Connection:
    def __init__(self):
        self.value = Cursor()

    def cursor(self):
        return self.value


class SimulatedWorkloadTests(unittest.TestCase):
    def test_all_published_profiles_and_record_annotations_validate(self):
        for profile, count in [("boundary32", 448), ("shifted29", 406), ("nullzero24", 336)]:
            summary, _, fixtures, _ = workload.read_workload(profile=profile)
            self.assertEqual(summary["templates"], 560)
            self.assertEqual(summary["role_records"], 2240)
            self.assertEqual(summary["policy_labels"], {"allow": 1145, "deny": 1095})
            self.assertEqual(summary["fixture_rows"], count)
            self.assertEqual(len(fixtures), 14)

    def test_modified_dataset_is_rejected_before_connection(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "dataset"
            shutil.copytree(workload.DATA, destination)
            with (destination / "records.jsonl").open("a", encoding="utf-8") as stream:
                stream.write("{}\n")
            with self.assertRaises(ValueError):
                workload.read_workload(destination)

    def test_import_is_parameterized_and_does_not_drop_or_provision_accounts(self):
        _, schema, fixtures, roles = workload.read_workload()
        connection = Connection()
        workload.load_fixture(connection, schema, fixtures, roles)
        self.assertEqual(len(connection.value.batches), 14)
        self.assertEqual(sum(len(rows) for _, rows in connection.value.batches), 448)
        for sql, rows in connection.value.batches:
            self.assertIn("%s", sql)
            self.assertTrue(sql.startswith("INSERT INTO `realistic_"))
            self.assertTrue(all(len(row) == sql.count("%s") for row in rows))
        self.assertTrue(all(not sql.strip().upper().startswith(("DROP", "TRUNCATE", "CREATE USER", "GRANT"))
                            for sql in connection.value.statements))


if __name__ == "__main__":
    unittest.main()
