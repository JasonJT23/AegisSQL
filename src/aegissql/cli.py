import argparse
import importlib.resources
import json
from pathlib import Path
from .pipeline import Request, run, pidg_messages
from .pidg import FixturePIDG, LocalPIDG
from .database import SQLiteDemoExecutor, OceanBaseExecutor
from .sql_generator import SQLAPI


def demo(cases_path=None):
    source = Path(cases_path).read_text() if cases_path else importlib.resources.files("aegissql").joinpath("data/cases.json").read_text()
    cases = json.loads(source)
    results = []
    for case in cases:
        request = Request.from_dict(case["request"])
        pidg = FixturePIDG(case["fixture"]['pidg_responses'])
        executor = SQLiteDemoExecutor(request.policy)
        try:
            result = run(request, pidg, lambda messages: case["fixture"]["sql"], executor)
        finally:
            executor.close()
        passed = result["status"] == case["expected_status"] and result["sql_calls"] == case["expected_sql_calls"]
        if "expected_rows" in case:
            passed = passed and result.get("execution", {}).get("rows") == case["expected_rows"]
        result.update(case_id=case["id"], expected_status=case["expected_status"], check_passed=passed)
        results.append(result)
    return {"mode": "OFFLINE_FIXTURE_WITH_REAL_SQLITE_AUTHORIZATION", "model_inference": False,
            "network_calls": 0, "cases": results, "passed": all(r["check_passed"] for r in results)}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="aegissql")
    subs = parser.add_subparsers(dest="command", required=True)
    d = subs.add_parser("demo", help="Run labeled fixtures and real restricted SQLite queries; no model/API")
    d.add_argument("--cases")
    d.add_argument("--output")
    i = subs.add_parser("infer", help="Run real PIDG inference; SQL API/OB requires --execute-live")
    i.add_argument("--config", required=True)
    i.add_argument("--input", required=True)
    i.add_argument("--execute-live", action="store_true")
    p = subs.add_parser("prepare-training", help="Tokenize PIDG SFT supervision; no model inference")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--base-model", required=True)
    t = subs.add_parser("train", help="Validate data by default; --execute explicitly starts GPU training")
    t.add_argument("--config", required=True)
    t.add_argument("--execute", action="store_true")
    t.add_argument("--resume")
    t.add_argument("--max-steps", type=int, help="Explicit smoke training; never paper evidence")
    args = parser.parse_args(argv)
    if args.command == "demo":
        result = demo(args.cases)
        if args.output:
            output = Path(args.output)
            if output.exists():
                raise FileExistsError("Refusing to overwrite demo output")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1
    if args.command == "prepare-training":
        from .pidg_training import prepare
        result = prepare(args.source, args.output, args.base_model)
    else:
        cfgpath = Path(args.config).resolve()
        cfg = json.loads(cfgpath.read_text())
        if args.command == "train":
            from .pidg_training import train
            result = train(cfg, cfgpath.parent, execute=args.execute, resume=args.resume, max_steps=args.max_steps)
        else:
            request = Request.from_dict(json.loads(Path(args.input).read_text()))
            pidg_config = cfg['pidg']
            pidg = LocalPIDG(str((cfgpath.parent / pidg_config["base_model"]).resolve()),
                str((cfgpath.parent / pidg_config["adapter"]).resolve()), device=pidg_config.get("device", "cuda"))
            sql = SQLAPI(cfg["sql_api"], allow_live=args.execute_live)
            backend = cfg.get("executor", {"kind": "sqlite_demo"})
            executor = SQLiteDemoExecutor(request.policy) if backend["kind"] == "sqlite_demo" else OceanBaseExecutor(backend, allow_live=args.execute_live)
            try:
                result = run(request, pidg, sql, executor)
            finally:
                if hasattr(executor, "close"):
                    executor.close()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0
