
from pathlib import Path
import argparse,ast,datetime,hashlib,itertools,json,os,re,subprocess,sys,tempfile,time,venv

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".validation"


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", help="Optional local tokenizer directory; never downloads weights")
    parser.add_argument("--reference-encoded", help="Optional frozen encoded reference for positive-token equivalence")
    parser.add_argument("--build-wheel", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1")
    state = {"status": "RUNNING", "started": now(), "stages": {}, "model_inference": False,
             "GPU_training": False, "external_API_or_OB": False}

    def command(name, argv, cwd=ROOT):
        with (WORK / (name + ".log")).open("w") as log:
            subprocess.run(argv, cwd=cwd, env=env, check=True, stdout=log, stderr=subprocess.STDOUT)

    def lint():
        count = 0
        obsolete = re.compile(r"plugin|policygate|route[-_]b|v1r", re.I)
        for folder in [ROOT / "src", ROOT / "scripts", ROOT / "tests"]:
            for path in folder.rglob("*.py"):
                source = path.read_text()
                ast.parse(source); count += 1

                if path.name != "validate_release.py" and obsolete.search(source):
                    raise ValueError("Obsolete component terminology: " + path.relative_to(ROOT).as_posix())
                if any(ord(c) in range(0x4e00, 0xa000) for c in source):
                    raise ValueError("Release code documentation must be English: " + path.relative_to(ROOT).as_posix())
        for path in ROOT.rglob("*.md"):
            if any(part in {".validation", "build", "assets"} or part.endswith(".egg-info") for part in path.relative_to(ROOT).parts):
                continue
            if path.stat().st_size >= 10000:
                raise ValueError("Markdown must be split: " + path.relative_to(ROOT).as_posix())
            text = path.read_text()
            if obsolete.search(text) or any(ord(c) in range(0x4e00, 0xa000) for c in text):
                raise ValueError("Release documentation must use English paper terminology: " + path.relative_to(ROOT).as_posix())
            if re.search(r"/(?:data|home|tmp|mnt)/", text):
                raise ValueError("Machine-specific absolute path in documentation")
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if "://" not in target and not target.startswith("#") and not (path.parent / target.split("#")[0]).exists():
                    raise ValueError("Broken local link: " + target)
        if (ROOT / "README_ZH.md").exists():
            raise ValueError("The default release documentation must be English")
        return {"python_files": count, "paper_terminology": "PIDG/SCDG", "documentation_language": "English"}

    def unit():
        command("unit", [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"])
        return {"log": ".validation/unit.log"}

    def isolated():
        with tempfile.TemporaryDirectory(prefix="aegissql_clean_") as temporary:
            base = Path(temporary)
            venv.EnvBuilder(with_pip=False).create(base / "venv")
            python = base / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            output = subprocess.check_output([str(python), "-I", "-B", str(ROOT / "scripts/demo.py")], cwd=base, text=True)
            result = json.loads(output)
            if not result["passed"] or result["model_inference"] or result["network_calls"]:
                raise ValueError("Isolated fixture demo failed")
            save(WORK / "isolated_demo.json", result)
            return {"cases": len(result["cases"]), "third_party_packages_installed": False, "cwd": "fresh temporary directory"}

    def tokenization():
        if not args.tokenizer:
            return {"status": "NOT_REQUESTED"}
        sys.path.insert(0, str(ROOT / "src"))
        from aegissql.pidg_training import prepare, validate_data
        output = WORK / "encoded/train.pidg.jsonl"
        if output.exists():
            output.unlink()
        report = prepare(ROOT / "data/pidg_train.jsonl", output, str(Path(args.tokenizer).resolve()))
        config = json.loads((ROOT / "configs/train.pidg.json").read_text())
        config["data"] = str(output)
        _, audit = validate_data(config, ROOT)
        report["expected_updates"] = audit["expected_updates"]
        if args.reference_encoded:
            count = 0
            with output.open() as a, Path(args.reference_encoded).open() as b:
                for left, right in itertools.zip_longest(a, b):
                    if left is None or right is None:
                        raise ValueError("Reference training cardinality mismatch")
                    x, y = json.loads(left), json.loads(right)
                    for field in ["source_key", "input_ids", "attention_mask", "labels"]:
                        if x[field] != y[field]:
                            raise ValueError("Positive training token mismatch: " + field)
                    count += 1
            if count != 2458:
                raise ValueError("Expected2458 matched sources")
            manifest = json.loads((ROOT / "data/pidg_train.manifest.json").read_text())
            manifest["token_equivalence_to_original"] = "PASS_ALL_2458_POSITIVE_SEQUENCES"
            save(ROOT / "data/pidg_train.manifest.json", manifest)
            report["positive_sequences_equal_to_frozen_reference"] = count
        return report

    def wheel():
        if not args.build_wheel:
            return {"status": "NOT_REQUESTED"}
        command("wheel", [sys.executable, "-B", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                          "--no-index", "--no-cache-dir", "--wheel-dir", str(WORK / "wheels"), "."])
        import zipfile
        wheels = sorted((WORK / "wheels").glob("*.whl"))
        if not wheels:
            raise ValueError("No wheel built")
        with tempfile.TemporaryDirectory(prefix="aegissql_wheel_") as temporary:
            base = Path(temporary)
            venv.EnvBuilder(with_pip=False).create(base / "venv")
            python = base / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

            with zipfile.ZipFile(wheels[-1]) as z:
                z.extractall(base / "package")
            code = "import sys,json;sys.path.insert(0,sys.argv[1]);from aegissql.cli import demo;r=demo();assert r['passed'];print(json.dumps({'cases':len(r['cases']),'passed':r['passed']}))"
            result = subprocess.check_output([str(python), "-I", "-B", "-c", code, str(base / "package")], cwd=base, text=True)
            return {"wheel": wheels[-1].name, "isolated_result": json.loads(result)}

    stages = [("syntax_and_docs", lint), ("unit_tests", unit), ("isolated_demo", isolated),
              ("training_token_equivalence", tokenization), ("wheel", wheel)]
    for name, fn in stages:
        state["stage"] = name
        save(WORK / "state.json", state)
        print("STAGE", name, flush=True)
        started = time.monotonic()
        try:
            result = fn()
        except Exception as exc:
            state.update(status="FAILED", reason=str(exc), finished=now())
            save(WORK / "state.json", state)
            raise
        state["stages"][name] = {"status": "PASS", "seconds": time.monotonic() - started, "result": result}
        save(WORK / "state.json", state)
    state.update(status="PASS_CPU_RELEASE_CANDIDATE", finished=now())
    save(WORK / "state.json", state)
    save(ROOT / "VALIDATION.json", state)
    print(state["status"], flush=True)


if __name__ == "__main__":
    main()
