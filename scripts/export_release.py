
from pathlib import Path
import hashlib,json,zipfile

ROOT = Path(__file__).resolve().parents[1]
OMIT = {".git", ".validation", "assets", "runs", "build", "dist", "__pycache__", ".venv"}


def main():
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(ROOT)
        if any(part in OMIT or part.endswith(".egg-info") for part in rel.parts):
            continue
        if p.suffix in {".log", ".pyc", ".safetensors", ".pt", ".bin"}:
            continue
        files.append(p)
    target = ROOT.parent / "AegisSQL_github_candidate_20261129.zip"
    temporary = target.with_suffix(".writing")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for p in files:
            archive.write(p, "AegisSQL/" + p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip():
            raise RuntimeError("Source ZIP CRC mismatch")
        for p in files:
            if hashlib.sha256(archive.read("AegisSQL/" + p.relative_to(ROOT).as_posix())).digest() != hashlib.sha256(p.read_bytes()).digest():
                raise RuntimeError("Export mismatch")
    temporary.replace(target)
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(sha + "  " + target.name + "\n")
    print(json.dumps({"file": target.name, "bytes": target.stat().st_size,
                      "source_files": len(files), "sha256": sha, "uploaded": False}))


if __name__ == "__main__":
    main()
