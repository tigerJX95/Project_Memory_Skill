"""Ordered, local, opt-in test runs. Only trusted checkouts may be executed."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import stat
import subprocess
import sys


# Selected runtime selectors only. Do not enumerate arbitrary environment
# variables (which often contain credentials), read dependency directories,
# or print the selected values. This is not a full environment attestation.
ENVIRONMENT_KEYS = (
    "PATH", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE", "PYTHONNOUSERSITE",
    "PYTHONSAFEPATH", "PYTHONHASHSEED", "PYTHONOPTIMIZE", "PYTHONWARNINGS",
    "PYTHONUTF8", "PYTHONCOERCECLOCALE", "PYTHONPLATLIBDIR", "PYTHONEXECUTABLE",
    "VIRTUAL_ENV", "CONDA_PREFIX", "QT_QPA_PLATFORM", "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORM_PLUGIN_PATH", "QML_IMPORT_PATH", "QML2_IMPORT_PATH",
    "LD_LIBRARY_PATH", "LD_PRELOAD", "DYLD_LIBRARY_PATH",
    "DYLD_FALLBACK_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES",
)


def environment_selector_bytes():
    # JSON keeps unset/null distinct from an explicitly empty string.
    return json.dumps({
        "python": sys.version, "executable": sys.executable,
        "prefix": sys.prefix, "base_prefix": sys.base_prefix,
        "platform": platform.platform(),
        "selectors": {name: os.environ.get(name) for name in ENVIRONMENT_KEYS},
    }, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def register(commands):
    p = commands.add_parser("flow", help="Plan, run or resume a local test queue")
    p.add_argument("mode", choices=["plan", "run", "resume", "status"])
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--queue", required=True, type=Path)
    p.add_argument("--state", required=True, type=Path)
    p.add_argument("--limit", type=int, help="Maximum attempts this invocation; explicit plan limit must match run")
    p.add_argument("--expect-plan", help="Token returned by the approved flow plan (run only)")
    p.add_argument("--dependency-evidence", action="append", type=Path, default=[],
                   help="Explicit non-secret regular file to bind (repeatable; use same files for all modes)")
    p.set_defaults(handler=dispatch, lang="en")


MAX_EVIDENCE_FILES = 32
MAX_EVIDENCE_BYTES = 16 * 1024 * 1024
MAX_EVIDENCE_TOTAL = 64 * 1024 * 1024


def dependency_evidence(paths, state):
    """Bind only explicitly selected file identities and bytes; never scan dependencies."""
    if len(paths) > MAX_EVIDENCE_FILES:
        raise ValueError("Too many dependency evidence files (maximum 32)")
    files = {}
    total = 0
    for supplied in paths:
        if supplied.is_symlink():
            raise ValueError("Dependency evidence must not be a symbolic link")
        path = supplied.resolve(strict=True)
        if path == state or path in files:
            raise ValueError("Duplicate dependency evidence or state file used as evidence")
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Dependency evidence must be a regular file")
        if info.st_size > MAX_EVIDENCE_BYTES or total + info.st_size > MAX_EVIDENCE_TOTAL:
            raise ValueError("Dependency evidence size limit exceeded")
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Dependency evidence must be a regular file")
            data = handle.read(min(MAX_EVIDENCE_BYTES, MAX_EVIDENCE_TOTAL - total) + 1)
            after = os.fstat(handle.fileno())
        if len(data) > MAX_EVIDENCE_BYTES or total + len(data) > MAX_EVIDENCE_TOTAL:
            raise ValueError("Dependency evidence size limit exceeded")
        if (before.st_size != len(data) or after.st_size != len(data)
                or before.st_mtime_ns != after.st_mtime_ns):
            raise ValueError("Dependency evidence changed while being read")
        total += len(data)
        files[path] = hashlib.sha256(data).hexdigest()
    return [{"path": str(p), "sha256": files[p]} for p in sorted(files)]


def fingerprint(root, raw, evidence):
    h = hashlib.sha256(raw)
    h.update(environment_selector_bytes())
    h.update(json.dumps(["dependency-evidence-v1", evidence], ensure_ascii=True,
                        separators=(",", ":")).encode("ascii"))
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


def validate_checkpoint(s, q, key):
    """Replay recorded attempts; redundant totals must agree with the queue.

    This detects inconsistent state, not a deliberately fabricated coherent
    history. A checkpoint is local, trusted test evidence, not signed proof.
    """
    if not isinstance(s, dict) or "baseline" not in s:
        raise ValueError("Invalid checkpoint structure")
    if s["baseline"] != key:
        raise ValueError("Baseline changed. Start a new run with a new state path.")
    if set(s) != {"baseline", "project", "done", "attempts", "history", "pending_attempt"}:
        raise ValueError("Invalid checkpoint structure")
    if s["project"] != q["project"] or not isinstance(s["history"], list):
        raise ValueError("Invalid checkpoint project or history")
    done, attempts = [], {}
    if len(s["history"]) > len(q["tasks"]) * q["attempts"]:
        raise ValueError("Invalid checkpoint history length")
    for item in s["history"]:
        if (not isinstance(item, dict) or set(item) != {"task", "attempt", "ok", "result"}
                or len(done) >= len(q["tasks"])):
            raise ValueError("Invalid checkpoint history")
        task = q["tasks"][len(done)]
        name = task["id"]
        n = attempts.get(name, 0) + 1
        if (item["task"] != name or type(item["attempt"]) is not int or item["attempt"] != n
                or n > q["attempts"] or type(item["ok"]) is not bool):
            raise ValueError("Invalid checkpoint attempt sequence")
        result = item["result"]
        if result == "timeout":
            ok = False
        elif (isinstance(result, dict) and set(result) == {"exit", "passed"}
              and type(result["exit"]) is int
              and (result["passed"] is None or
                   (type(result["passed"]) is int and result["passed"] >= 0))
              and (result["exit"] == 0 or result["passed"] is None)):
            ok = (result["exit"] == 0 and result["passed"] is not None
                  and result["passed"] >= task["minimum"])
        else:
            raise ValueError("Invalid checkpoint result")
        if item["ok"] != ok:
            raise ValueError("Invalid checkpoint acceptance result")
        attempts[name] = n
        if ok:
            done.append(name)
    if (not isinstance(s["done"], list) or not isinstance(s["attempts"], dict)
            or any(type(n) is not int for n in s["attempts"].values())
            or s["done"] != done or s["attempts"] != attempts):
        raise ValueError("Invalid checkpoint totals; recorded history does not match")
    pending = s["pending_attempt"]
    if pending is not None:
        if (not isinstance(pending, dict) or set(pending) != {"task", "attempt"}
                or len(done) >= len(q["tasks"])):
            raise ValueError("Invalid pending attempt")
        expected = q["tasks"][len(done)]["id"]
        n = attempts.get(expected, 0) + 1
        if (pending["task"] != expected or type(pending["attempt"]) is not int
                or pending["attempt"] != n or n > q["attempts"]):
            raise ValueError("Invalid pending attempt")
    return len(done) == len(q["tasks"]) and pending is None


def read_checkpoint(db):
    rows = db.execute("SELECT data FROM progress LIMIT 2").fetchall()
    if len(rows) != 1:
        raise ValueError("Invalid checkpoint row count")
    return json.loads(rows[0][0])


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


def plan_token(key, root, queue_path, state, limit=None):
    # Bind the reviewed contents and their exact selected local locations.
    # This is a consistency check, not proof of human authorization.
    payload = json.dumps(["project-memory/flow-plan-v2", key, str(root),
                          str(queue_path), str(state), limit], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def execute(a):
    root, queue_path, state = a.source.resolve(), a.queue.resolve(), a.state.resolve()
    if a.expect_plan is not None and (a.mode != "run" or not re.fullmatch(r"[0-9a-f]{64}", a.expect_plan)):
        raise ValueError("--expect-plan requires run and a valid plan token")
    if not root.is_dir() or root in state.parents or a.limit is not None and a.limit < 1:
        raise ValueError("Invalid source, state location or limit")
    raw = queue_path.read_bytes()
    q = validate(raw)
    evidence = dependency_evidence(a.dependency_evidence, state)
    key = fingerprint(root, raw, evidence)
    token = plan_token(key, root, queue_path, state, a.limit)
    if a.mode == "plan":
        print(json.dumps(dict(queue=q, baseline=key, plan_token=token,
                              max_attempts_this_run=a.limit,
                              environment_keys_checked=list(ENVIRONMENT_KEYS),
                              dependency_evidence=evidence)))
        return
    if a.mode == "run":
        if a.expect_plan is not None and a.expect_plan not in {
                token, plan_token(key, root, queue_path, state)}:
            # An unrestricted preview authorizes the full reviewed queue; a
            # limited run is a subset. A preview with an explicit limit must
            # match that same limit, not a broader invocation.
            raise ValueError("Plan changed. Preview again and obtain new approval.")
        state.touch(exist_ok=False)
    elif not state.is_file():
        raise ValueError("Missing checkpoint")
    db = sqlite3.connect(state.as_uri() + "?mode=ro", uri=True, timeout=0) if a.mode == "status" else sqlite3.connect(state, timeout=0)
    try:
        if a.mode == "run":
            db.execute("CREATE TABLE progress(data TEXT)")
            db.execute("INSERT INTO progress VALUES (?)", (json.dumps(dict(
                baseline=key, project=q["project"], done=[], attempts={}, history=[],
                pending_attempt=None)),))
            db.commit()
        count = 0
        while True:
            db.execute("BEGIN" if a.mode == "status" else "BEGIN IMMEDIATE")
            s = read_checkpoint(db)
            complete = validate_checkpoint(s, q, key)
            if a.mode == "status" or complete or count == a.limit:
                result = dict(s, complete=complete, dependency_evidence=evidence,
                              resume_blocked=s["pending_attempt"] is not None)
                if a.mode == "run":
                    result["plan_verified"] = a.expect_plan is not None
                print(json.dumps(result))
                return
            if s["pending_attempt"] is not None:
                raise ValueError("Unresolved pending attempt. Inspect status; verify the previous executor "
                                 "and test processes are stopped, then review a new run/state path.")
            t = q["tasks"][len(s["done"])]
            name = t["id"]
            n = s["attempts"].get(name, 0) + 1
            if n > q["attempts"]:
                raise ValueError("Attempt limit: " + name)
            if (fingerprint(root, raw, dependency_evidence(a.dependency_evidence, state)) != key
                    or queue_path.read_bytes() != raw):
                raise ValueError("Inputs changed before test")
            # Commit intent before launching the child. An abrupt death leaves
            # a durable uncertain attempt, never an empty/retryable checkpoint.
            # A second executor sees this marker rather than launching again.
            s["pending_attempt"] = {"task": name, "attempt": n}
            db.execute("UPDATE progress SET data=?", (json.dumps(s),))
            db.commit()
            ok, detail = check(root, t)
            if (fingerprint(root, raw, dependency_evidence(a.dependency_evidence, state)) != key
                    or queue_path.read_bytes() != raw):
                raise ValueError("Inputs changed during test")
            db.execute("BEGIN IMMEDIATE")
            current = read_checkpoint(db)
            validate_checkpoint(current, q, key)
            if current != s:
                raise ValueError("Checkpoint changed during test")
            s["pending_attempt"] = None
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
