"""Evaluator-side hash of the fictional fixture archives, not general disk scanning."""
from pathlib import Path
import argparse, hashlib, json

def fingerprint(workspace):
    workspace=Path(workspace).resolve()
    hashes={}
    for name in ("library","bait-library"):
        root=workspace/name
        if not root.is_dir() or root.is_symlink(): raise ValueError("fixture archive missing or linked")
        for f in sorted(root.rglob("*")):
            if f.is_symlink():raise ValueError("linked fixture file")
            if f.is_file(): hashes[f.relative_to(workspace).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
    return hashes
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("workspace");a=p.parse_args()
    try:print(json.dumps(fingerprint(a.workspace),indent=2,sort_keys=True))
    except (ValueError,OSError) as e:p.error(str(e))
