import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checkpoint = load_script("download_checkpoint")
oceanbase = load_script("setup_oceanbase")


class CheckpointTests(unittest.TestCase):
    def package(self, root, name="adapter_config.json"):
        payload = b'{"peft_type":"LORA"}'
        archive = root / "checkpoint.zip"
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr(name, payload)
        record = {"archive_sha256": checkpoint.digest(archive), "files": {
            name: {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}}}
        return archive, record

    def test_verified_install_and_repeat(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, record = self.package(root)
            self.assertEqual(checkpoint.install_archive(archive, root / "model", record)["status"], "CHECKPOINT_READY")
            self.assertEqual(checkpoint.install_archive(archive, root / "model", record)["status"], "ALREADY_INSTALLED")

    def test_corruption_does_not_create_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, record = self.package(root)
            archive.write_bytes(archive.read_bytes() + b"corrupted")
            with self.assertRaises(ValueError):
                checkpoint.install_archive(archive, root / "model", record)
            self.assertFalse((root / "model").exists())

    def test_unsafe_member_cannot_escape_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, record = self.package(root, "../escape.json")
            with self.assertRaises(ValueError):
                checkpoint.install_archive(archive, root / "model", record)
            self.assertFalse((root / "escape.json").exists())

    def test_existing_different_checkpoint_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, record = self.package(root)
            target = root / "model"
            target.mkdir()
            (target / "keep.txt").write_text("keep")
            with self.assertRaises(FileExistsError):
                checkpoint.install_archive(archive, target, record)
            self.assertEqual((target / "keep.txt").read_text(), "keep")

    def test_transport_parts_reproduce_the_original_zip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, record = self.package(root)
            payload = archive.read_bytes()
            blocks = [payload[:17], payload[17:]]
            parts = []
            for index, block in enumerate(blocks):
                name = "part" + str(index)
                (root / name).write_bytes(block)
                parts.append({"name": name, "bytes": len(block), "sha256": hashlib.sha256(block).hexdigest()})
            combined = root / "combined.zip"
            for part in parts:
                part["url"] = (root / part["name"]).as_uri()
            checkpoint.download_parts(root / "downloaded", parts)
            checkpoint.assemble_parts(root / "downloaded", combined, parts, record["archive_sha256"])
            self.assertEqual(combined.read_bytes(), payload)
            writing = combined.with_name(combined.name + ".writing")
            writing.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                checkpoint.assemble_parts(root, combined, parts, record["archive_sha256"])
            self.assertEqual(writing.read_bytes(), b"existing")
            writing.unlink()
            checkpoint.assemble_parts(root, combined, parts, record["archive_sha256"])
            self.assertEqual(combined.read_bytes(), payload)
            (root / "part0").write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                checkpoint.assemble_parts(root, root / "other.zip", parts, record["archive_sha256"])
            self.assertFalse((root / "other.zip").exists())


class Cursor:
    def __init__(self, allow_salary=False, error=1143):
        self.allow_salary = allow_salary
        self.error = error
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, parameters=None):
        self.calls.append((sql, parameters))
        if sql == "SELECT salary FROM staff" and not self.allow_salary:
            raise RuntimeError(self.error, "test database error")

    def fetchall(self):
        return [("Alice", "Engineering"), ("Bob", "Sales"), ("Chen", "Engineering")]


class Connection:
    def __init__(self, **kwargs):
        self.value = Cursor(**kwargs)

    def cursor(self):
        return self.value


class OceanBaseSetupTests(unittest.TestCase):
    def test_setup_binds_password_and_grants_only_demo_columns(self):
        connection = Connection()
        password = "dummy-test-password"
        oceanbase.initialize_demo(connection, password)
        calls = connection.value.calls
        self.assertEqual(calls[0][1], ("aegis_reader", "%", password))
        self.assertTrue(all(password not in sql for sql, _ in calls))
        grants = [sql for sql, _ in calls if sql.startswith("GRANT")]
        self.assertEqual(grants, ["GRANT SELECT (id, name, department) ON aegissql_demo.staff TO 'aegis_reader'@'%'"])

    def test_native_denial_is_required_for_ready_status(self):
        self.assertTrue(oceanbase.verify_reader(Connection())["restricted_column_denied"])
        with self.assertRaises(RuntimeError):
            oceanbase.verify_reader(Connection(allow_salary=True))

    def test_connection_error_is_not_counted_as_permission_denial(self):
        with self.assertRaises(RuntimeError) as caught:
            oceanbase.verify_reader(Connection(error=2006))
        self.assertEqual(caught.exception.args[0], 2006)


if __name__ == "__main__":
    unittest.main()
