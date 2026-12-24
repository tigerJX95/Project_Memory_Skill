"""Ordered, local, opt-in test runs. Only trusted checkouts may be executed."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import subprocess
import sys


def register(commands):
    p = commands.add_parser("flow", help="Plan, run or resume a local test queue")
    p.add_argument("mode", choices=["plan", "run", "resume", "status"])
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--queue", required=True, type=Path)
    p.add_argument("--state", required=True, type=Path)
    p.add_argument("--limit", type=int)
    p.set_defaults(handler=dispatch, lang="en")


def fingerprint(root, raw):
    h = hashlib.sha256(raw)
    h.update(repr((sys.version, sys.executable, platform.platform(),
                   os.getenv("QT_QPA_PLATFORM"))).encode())
    for path in [Path(__file__), Path(__file__).with_name("project_memory.py")]:
        h.update(path.read_bytes())
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if {".git", "__pycache__", ".venv", ".pytest_cache"} & set(rel.parts):
            continue
        if path.is_symlink():
            raise ValueError("Unsafe link: " + str(rel))
        if path.is_file():
            h.update(json.dumps(rel.as_posix()).encode())
            h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def validate(raw):
    q = json.loads(raw)
    if set(q) != {"project", "attempts", "tasks"} or not isinstance(q["project"], str):
        raise ValueError("Invalid queue")
    if not isinstance(q["tasks"], list) or not q["tasks"] or type(q["attempts"]) != int or not 1 <= q["attempts"] <= 5:
        raise ValueError("Invalid limits")
    ids = set()
    for t in q["tasks"]:
        if set(t) != {"id", "checks", "minimum", "timeout"}:
            raise ValueError("Invalid task")
        if not isinstance(t["id"], str) or not re.fullmatch(r"[a-z0-9_-]+", t["id"]) or t["id"] in ids:
            raise ValueError("Invalid or duplicate task")
        ids.add(t["id"])
        checks = t["checks"]
        if not isinstance(checks, list) or not checks or not all(
                isinstance(c, str) and re.fullmatch(r"tests\.test_\w+", c) for c in checks
        ) and checks != ["discover"]:
            raise ValueError("Unsupported check")
        if len(set(checks)) != len(checks) or type(t["minimum"]) != int or t["minimum"] < 1:
            raise ValueError("Invalid minimum or duplicate check")
        if type(t["timeout"]) != int or not 1 <= t["timeout"] <= 900:
            raise ValueError("Invalid timeout")
    return q


def check(root, task):
    checks = task["checks"]
    args = ["-m", "unittest", *checks]
    if checks == ["discover"]:
        args += ["-s", "tests"]
    try:
        result = subprocess.run([sys.executable, "-B", *args], cwd=root,
                                timeout=task["timeout"], stderr=subprocess.PIPE,
                                encoding="utf8", errors="replace",
                                env=dict(os.environ, PYTHONIOENCODING="utf8"))
    except subprocess.TimeoutExpired:
        return False, "timeout"
    log = result.stderr.strip()
    match = re.search(r"^Ran (\d+) tests? in .*?\n\s*OK\Z", log, re.M)
    ok = result.returncode == 0 and match and int(match[1]) >= task["minimum"]
    if not ok:
        print(log[-1500:], file=sys.stderr)
    return bool(ok), dict(exit=result.returncode, passed=int(match[1]) if match and not result.returncode else None)


def dispatch(a):
    try:
        execute(a)
    except (TypeError, KeyError, sqlite3.Error, AttributeError) as exc:
        raise ValueError(str(exc)) from exc


def execute(a):
    root, state = a.source.resolve(), a.state.resolve()
    if not root.is_dir() or root in state.parents or a.limit is not None and a.limit < 1:
        raise ValueError("Invalid source, state location or limit")
    raw = a.queue.read_bytes()
    q = validate(raw)
    key = fingerprint(root, raw)
    if a.mode == "plan":
        print(json.dumps(dict(queue=q, baseline=key)))
        return
    if a.mode == "run":
        state.touch(exist_ok=False)
    elif not state.is_file():
        raise ValueError("Missing checkpoint")
    db = sqlite3.connect(state, timeout=0)
    try:
        if a.mode == "run":
            db.execute("CREATE TABLE progress(data TEXT)")
            db.execute("INSERT INTO progress VALUES (?)", (json.dumps(dict(
                baseline=key, project=q["project"], done=[], attempts={}, history=[])),))
            db.commit()
        count = 0
        while True:
            db.execute("BEGIN IMMEDIATE")
            s = json.loads(db.execute("SELECT data FROM progress").fetchone()[0])
            if s["baseline"] != key:
                raise ValueError("Baseline changed. Start a new run with a new state path.")
            if a.mode == "status" or len(s["done"]) == len(q["tasks"]) or count == a.limit:
                print(json.dumps(dict(s, complete=len(s["done"]) == len(q["tasks"]))))
                return
            t = q["tasks"][len(s["done"])]
            name = t["id"]
            n = s["attempts"].get(name, 0) + 1
            if n > q["attempts"]:
                raise ValueError("Attempt limit: " + name)
            ok, detail = check(root, t)
            if fingerprint(root, raw) != key or a.queue.read_bytes() != raw:
                raise ValueError("Inputs changed during test")
            s["attempts"][name] = n
            s["history"].append(dict(task=name, attempt=n, ok=ok, result=detail))
            if ok:
                s["done"].append(name)
            db.execute("UPDATE progress SET data=?", (json.dumps(s),))
            db.commit()
            print(json.dumps(s["history"][-1]), flush=True)
            if not ok and n == q["attempts"]:
                raise ValueError("Acceptance failed: " + name)
            count += 1
    finally:
        db.close()
