
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--revision", required=True, help="Verified Qwen upstream commit; no implicit main")
parser.add_argument("--output", default="assets/Qwen2.5-Coder-7B-Instruct")
args = parser.parse_args()
from huggingface_hub import snapshot_download
snapshot_download(repo_id="Qwen/Qwen2.5-Coder-7B-Instruct", revision=args.revision,
                  local_dir=Path(args.output), ignore_patterns=["*.gguf"])
