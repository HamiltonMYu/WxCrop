#!/usr/bin/env python3
"""Compare the Agent files of this repository with a freeze manifest of a test set.

    python verify_agent_freeze.py [--manifest FILE] [--ref GIT_REF | --worktree]

A freeze manifest (freeze_manifests/<set>.json) lists the SHA-256 of every Agent file (Agents/*.py and api.py) as it
was when the test set was frozen. The default manifest is the one of the final set, variant_20261211. The default
reference is the tag benchmark-final-agent, the first commit of this repository. --worktree reads the files of the
working folder instead. The script prints how many files agree byte for byte and names the others.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def agent_files(manifest: dict) -> dict:
    return {k: v for k, v in sorted(manifest["files"].items()) if k.startswith("Agents/") or k == "api.py"}


def digest(files: dict) -> str:
    text = "".join(f"{path}\t{sha}\n" for path, sha in sorted(files.items()))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_bytes(path: str, ref: str | None) -> bytes | None:
    if ref is None:
        f = ROOT / path
        return f.read_bytes() if f.is_file() else None
    done = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{path}"], capture_output=True)
    return done.stdout if done.returncode == 0 else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(HERE / "freeze_manifests" / "variant_20261211.json"))
    ap.add_argument("--ref", default="benchmark-final-agent")
    ap.add_argument("--worktree", action="store_true")
    args = ap.parse_args()
    ref = None if args.worktree else args.ref
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    frozen = agent_files(manifest)
    if ref is not None and subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", ref + "^{commit}"], capture_output=True).returncode != 0:
        print(f"The reference {ref!r} does not exist in this clone. Use a git clone, or --worktree for the files of this folder.")
        return 2
    same, different, missing = [], [], []
    for path, sha in frozen.items():
        data = read_bytes(path, ref)
        if data is None:
            missing.append(path)
        elif hashlib.sha256(data).hexdigest() == sha:
            same.append(path)
        else:
            different.append(path)
    where = "the working folder" if ref is None else ref
    print(f"Agent files in the freeze manifest: {len(frozen)}   read from: {where}")
    print(f"byte-identical: {len(same)}   different: {len(different)}   missing: {len(missing)}")
    for path in different:
        print("  different:", path)
    for path in missing:
        print("  missing:", path)
    print("Agent digest of the manifest:", digest(frozen))
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
