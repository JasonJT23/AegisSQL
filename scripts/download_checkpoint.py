import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def install_archive(archive, destination, record):
    if digest(archive) != record["archive_sha256"]:
        raise ValueError("Checkpoint archive checksum mismatch")
    destination = Path(destination).resolve()
    if destination.exists():
        if all((destination / name).is_file() and digest(destination / name) == info["sha256"]
               for name, info in record["files"].items()):
            return {"status": "ALREADY_INSTALLED", "directory": str(destination)}
        raise FileExistsError("Destination contains different files; select a fresh checkpoint directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix="checkpoint_") as temporary:
        temporary = Path(temporary)
        unpacked = temporary / "files"
        unpacked.mkdir()
        with zipfile.ZipFile(archive) as package:
            names = package.namelist()
            if len(names) != len(set(names)) or set(names) != set(record["files"]):
                raise ValueError("Unexpected checkpoint archive members")
            for member in package.infolist():
                name = member.filename
                if Path(name).name != name or "\\" in name or ":" in name or stat.S_ISLNK(member.external_attr >> 16):
                    raise ValueError("Unsafe checkpoint archive path")
                expected = record["files"][name]
                if member.file_size != expected["bytes"]:
                    raise ValueError("Checkpoint member size mismatch")
                target = unpacked / name
                with package.open(member) as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, 4 * 1024 * 1024)
                if digest(target) != expected["sha256"]:
                    raise ValueError("Checkpoint member checksum mismatch")
        unpacked.rename(destination)
    return {"status": "CHECKPOINT_READY", "directory": str(destination)}


def main():
    parser = argparse.ArgumentParser(description="Download and verify the fine-tuned PIDG quick-test checkpoint")
    parser.add_argument("--archive", type=Path, help="Use an already downloaded checkpoint ZIP")
    parser.add_argument("--output", type=Path, default=ROOT / "assets/pidg-finetuned")
    args = parser.parse_args()
    record = json.loads((ROOT / "models/registry.json").read_text(encoding="utf-8"))["quick_test_checkpoint"]
    archive = args.archive
    if archive is None:
        if record.get("publication_status") == "pending":
            raise RuntimeError("Checkpoint release is pending; use --archive with an author-provided pidg-finetuned.zip")
        parent = args.output.resolve().parent
        parent.mkdir(parents=True, exist_ok=True)
        archive = parent / ".pidg-finetuned.zip"
        if not archive.is_file() or digest(archive) != record["archive_sha256"]:
            print("Downloading fine-tuned PIDG checkpoint...", flush=True)
            with urllib.request.urlopen(record["download_url"], timeout=120) as source, archive.open("wb") as out:
                shutil.copyfileobj(source, out, 4 * 1024 * 1024)
    print(json.dumps(install_archive(archive, args.output, record), indent=2))


if __name__ == "__main__":
    main()
