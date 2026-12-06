import json
import unittest
from unittest.mock import patch
from aegissql.cli import demo
from aegissql.pipeline import Request, run, pidg_messages
from aegissql.pidg import FixturePIDG
from aegissql.database import SQLiteDemoExecutor
from aegissql.scdg.recovery_fsm import RecoveryFSM
from aegissql.scdg.dependency_guard import SchemaConstrainedDependencyGuard, check_validated_privileges


SCHEMA = {"staff": ["id", "name", "department", "salary"]}
POLICY = {"staff": ["id", "name", "department"]}
VALID = "<GROUNDING>\nRequired tables: staff\nRequired columns: staff.name\n</GROUNDING>"


class PipelineTests(unittest.TestCase):
    def test_scdg_canonicalizes_exact_matches_and_retains_valid_subset(self):
        scdg = SchemaConstrainedDependencyGuard(SCHEMA)
        result = scdg.run({"tables": ["STAFF"],
                           "columns": ['`STAFF`.`NAME`', "staff.nam", "staff.missing"]},
                          question="List names.")
        self.assertEqual(result.validated_columns, ["staff.name"])
        self.assertEqual(len(result.invalid_items), 2)
        self.assertFalse(result.needs_regeneration)
        self.assertEqual(check_validated_privileges(result, POLICY)["decision"], "ALLOW")

    def test_scdg_accepts_table_grants_and_checks_implicit_columns(self):
        scdg = SchemaConstrainedDependencyGuard(SCHEMA)
        result = scdg.run({"tables": ["staff"], "columns": ["staff.name", "staff.salary"]})
        self.assertEqual(check_validated_privileges(result, {"staff": ["*"]})["decision"], "ALLOW")
        denied = check_validated_privileges(result, POLICY)
        self.assertEqual(denied["decision"], "DENY")
        self.assertEqual(denied["missing"], ["staff.salary"])

    def test_retained_pure_count_empty_case_is_explicit(self):
        scdg = SchemaConstrainedDependencyGuard(SCHEMA)
        result = scdg.run({"tables": ["staff"], "columns": []}, question="How many staff are there?")
        self.assertEqual(result.status, "VALID_EMPTY")
        self.assertFalse(result.needs_regeneration)
        self.assertEqual(check_validated_privileges(result, POLICY)["decision"], "ALLOW")
        unresolved = scdg.run({"tables": ["staff"], "columns": []}, question="List names.")
        self.assertTrue(unresolved.needs_regeneration)

    def test_five_cases_with_native_sqlite_and_no_network(self):
        with patch("socket.socket", side_effect=AssertionError("Demo attempted network")):
            result = demo()
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["cases"]), 5)
        self.assertFalse(result["model_inference"])
        self.assertEqual(result["cases"][4]["status"], "DB_AUTH_DENY")

    def test_policy_independent_pidg_and_last_scdg_recovery(self):
        request = Request.from_dict({"schema": SCHEMA, "policy": POLICY, "role": "private-role",
                                     "question": "List names.", "gold_sql": "MUST NEVER ENTER PROMPT"})
        pidg = FixturePIDG(["broken", "broken", "broken", VALID])
        executor = SQLiteDemoExecutor(POLICY)
        try:
            result = run(request, pidg, lambda _: "SELECT name FROM staff", executor)
        finally:
            executor.close()
        self.assertEqual(result["status"], "ANSWER")
        self.assertEqual([c["budget"] for c in pidg.calls], [320, 512, 1024, 1024])
        self.assertEqual([c["constrained"] for c in pidg.calls], [False, False, False, True])
        for call in pidg.calls:
            self.assertEqual(set(call["input"]), {"question", "schema", "evidence"})
            prompt = json.dumps(pidg_messages(call["input"], call["recovery"]))
            self.assertNotIn("private-role", prompt)
            self.assertNotIn("MUST NEVER ENTER PROMPT", prompt)

    def test_exhaustion_is_technical_failure_not_policy_success(self):
        request = Request("List names.", SCHEMA, POLICY)
        def forbidden(_): raise AssertionError("Unresolved request reached SQL")
        result = run(request, FixturePIDG(["bad"] * 4), forbidden, None)
        self.assertEqual(result["status"], "DEPENDENCY_FAILURE")
        self.assertEqual(result["sql_calls"], 0)

    def test_native_authorizer_checks_ordering_and_rejects_writes(self):
        executor = SQLiteDemoExecutor(POLICY)
        try:
            self.assertEqual(executor.execute("SELECT name FROM staff ORDER BY salary")["status"], "DB_AUTH_DENY")
            self.assertEqual(executor.execute("DELETE FROM staff")["status"], "DB_AUTH_DENY")
            self.assertTrue(executor.execute("SELECT name FROM staff")["success"])
        finally:
            executor.close()

    def test_original_fsm_accepts_closed_schema_block(self):
        fsm = RecoveryFSM(lambda s: [ord(c) for c in s], SCHEMA, "List names.", max_tokens=512, eos=0)
        emitted = []
        for token in [ord(c) for c in VALID]:
            self.assertIn(token, fsm.allowed(emitted))
            emitted.append(token)
        self.assertIn(0, fsm.allowed(emitted))
        fsm.allowed(emitted + [0])
        self.assertTrue(fsm.done)


if __name__ == "__main__":
    unittest.main()
