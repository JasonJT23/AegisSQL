
from dataclasses import dataclass
import json
from .pidg_prompt import GROUND_SYSTEM, schema_only
from .scdg.dependency_guard import SchemaConstrainedDependencyGuard, check_validated_privileges

RECOVERY_BUDGETS = (512, 1024, 1024)


@dataclass(frozen=True)
class Request:
    question: str
    schema: dict
    policy: dict
    role: str = "reader"
    evidence: str = ""
    instruction: str | None = None

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value.get("question"), str) or not value["question"].strip():
            raise ValueError("question must be nonempty")
        schema = value.get("schema")
        if not isinstance(schema, dict) or not schema or any(not isinstance(v, list) or not v for v in schema.values()):
            raise ValueError("schema must map table names to nonempty column lists")
        if not isinstance(value.get("policy"), dict):
            raise ValueError("policy is required")
        return cls(**{k: value[k] for k in cls.__dataclass_fields__ if k in value})

    def pidg_input(self):

        result = {"question": self.question, "schema": self.schema, "evidence": self.evidence}
        if self.instruction is not None:
            result["instruction"] = schema_only(self.instruction)
        return result


def pidg_messages(value, recovery=False):

    if value.get("instruction") is not None:
        text = schema_only(value["instruction"])
    else:
        lines = ["##Instruction:", "Database schema:"]
        lines.extend(f"Table {table} has columns such as {', '.join(columns)}." for table, columns in value["schema"].items())
        if value.get("evidence"):
            lines.extend(["##Evidence:", value["evidence"]])
        text = "\n".join(lines)
    text += "\n\n### Question:\n" + value["question"]
    if recovery:
        text += ("\nExact schema identifiers: " + json.dumps(value["schema"], ensure_ascii=False)
                 + "\nReturn one complete <GROUNDING> block with Required tables and Required columns. "
                   "Use exact identifiers; include join/filter/group/order dependencies. "
                   "Use (none) only for a plain row count.")
    return [{"role": "system", "content": GROUND_SYSTEM}, {"role": "user", "content": text}]


def sql_messages(request, dependencies):
    value = request.pidg_input()
    context = schema_only(value["instruction"]) if "instruction" in value else json.dumps(value["schema"], ensure_ascii=False)
    if "instruction" not in value and value.get("evidence"):
        context += "\nEvidence: " + value["evidence"]
    text = context + "\nQuestion: " + request.question
    text += "\nDependency context: " + json.dumps(dependencies, ensure_ascii=False, sort_keys=True)
    text += "\nColumn-only tables: " + json.dumps(sorted(t for t, cols in request.policy.items() if "*" not in cols))
    text += "\nUse explicit columns for these tables, including COUNT."
    return [{"role": "system", "content": "Return one complete MySQL SELECT query or WITH query. Output only SQL."},
            {"role": "user", "content": text}]


def run(request, pidg, sql_generator, executor):

    value = request.pidg_input()
    scdg = SchemaConstrainedDependencyGuard(request.schema, db_id="example")

    first = pidg(value, budget=320, constrained=False, recovery=False)
    result = scdg.run(first["text"], question=request.question, generation=first.get("generation"))
    retries = []

    for index, budget in enumerate(RECOVERY_BUDGETS):
        if not result.needs_regeneration:
            break
        generated = pidg(value, budget=budget, constrained=index == 2, recovery=True)
        result = scdg.run(generated["text"], question=request.question, generation=generated.get("generation"))
        retries.append({"budget": budget, "schema_fsm": index == 2, 'scdg_status': result.status})
    authorization = check_validated_privileges(result, request.policy)
    event = {'pidg_source': pidg.kind, "dependencies": result.d_valid, 'scdg_status': result.status,
             'authorization': authorization, "recovery_attempts": retries, "sql_calls": 0}
    if result.needs_regeneration:
        return dict(event, status="DEPENDENCY_FAILURE")
    if authorization["decision"] == "DENY":
        return dict(event, status="POLICY_DENY")
    sql = sql_generator(sql_messages(request, result.d_valid))
    event.update(sql_calls=1, sql=sql)

    execution = executor.execute(sql)
    if not execution["success"] and execution.get("error_code") in {1142, 1143}:
        from .sql_rewrite import rewrite_count_star
        rewritten = rewrite_count_star(sql, request.policy, result.d_valid["columns"])
        if rewritten and rewritten != sql:
            event["sql_rewrite_retry"] = {"original_sql": sql, "rewritten_sql": rewritten,
                                           "first_execution": execution}
            execution = executor.execute(rewritten)
    status = "ANSWER" if execution["success"] else execution["status"]
    return dict(event, status=status, execution=execution)
