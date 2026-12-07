import argparse
from concurrent.futures import ThreadPoolExecutor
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


def assemble_parts(directory, archive, parts, expected_sha256):
    directory, archive = Path(directory), Path(archive)
    if len({part["name"] for part in parts}) != len(parts):
        raise ValueError("Duplicate checkpoint part names")
    for part in parts:
        name = part["name"]
        if Path(name).name != name or "\\" in name or ":" in name:
            raise ValueError("Unsafe checkpoint part name")
        source = directory / name
        if source.stat().st_size != part["bytes"] or digest(source) != part["sha256"]:
            raise ValueError("Checkpoint part checksum mismatch")
    temporary = archive.with_name(archive.name + ".writing")
    created = False
    try:
        with temporary.open("xb") as out:
            created = True
            for part in parts:
                with (directory / part["name"]).open("rb") as source:
                    shutil.copyfileobj(source, out, 4 * 1024 * 1024)
        if digest(temporary) != expected_sha256:
            raise ValueError("Combined checkpoint archive checksum mismatch")
        temporary.replace(archive)
    finally:
        if created and temporary.exists():
            temporary.unlink()


def download_parts(directory, parts):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(part):
        name = part["name"]
        if Path(name).name != name or "\\" in name or ":" in name:
            raise ValueError("Unsafe checkpoint part name")
        target = directory / name
        if target.is_file() and target.stat().st_size == part["bytes"] and digest(target) == part["sha256"]:
            return
        print("Downloading " + name, flush=True)
        with tempfile.TemporaryDirectory(dir=directory, prefix="part_") as temporary:
            temporary = Path(temporary) / "download"
            with urllib.request.urlopen(part["url"], timeout=120) as source, temporary.open("wb") as out:
                shutil.copyfileobj(source, out, 4 * 1024 * 1024)
            if temporary.stat().st_size != part["bytes"] or digest(temporary) != part["sha256"]:
                raise ValueError("Downloaded checkpoint part checksum mismatch")
            temporary.replace(target)

    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(fetch, parts))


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
    if archive is None and args.output.is_dir() and all(
            (args.output / name).is_file() and digest(args.output / name) == info["sha256"]
            for name, info in record["files"].items()):
        print(json.dumps({"status": "ALREADY_INSTALLED", "directory": str(args.output)}, indent=2))
        return
    part_directory = None
    if archive is None:
        if record.get("publication_status") == "pending":
            raise RuntimeError("Checkpoint release is pending; use --archive with an author-provided pidg-finetuned.zip")
        parent = args.output.resolve().parent
        parent.mkdir(parents=True, exist_ok=True)
        archive = parent / ".pidg-finetuned.zip"
        if not archive.is_file() or digest(archive) != record["archive_sha256"]:
            if record.get("parts"):
                part_directory = parent / ".pidg-finetuned.parts"
                download_parts(part_directory, record["parts"])
                assemble_parts(part_directory, archive, record["parts"], record["archive_sha256"])
            else:
                print("Downloading fine-tuned PIDG checkpoint...", flush=True)
                with urllib.request.urlopen(record["download_url"], timeout=120) as source, archive.open("wb") as out:
                    shutil.copyfileobj(source, out, 4 * 1024 * 1024)
    print(json.dumps(install_archive(archive, args.output, record), indent=2))
    if part_directory is not None:
        for part in record["parts"]:
            (part_directory / part["name"]).unlink()


if __name__ == "__main__":
    main()
