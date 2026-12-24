"""Optional actual Codex app-server skill discovery, not automatic model activation.

No credentials, model calls, live memory libraries, or global skill changes.
Linux test host with an already installed, trusted Codex CLI and Git required.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

from check_skill import inspect

TARGET = "project-memory-skill"


def summarize(response, installed, bare, description):
    if "error" in response:
        raise ValueError("skills/list returned an error")
    data = response.get("result", {}).get("data")
    if not isinstance(data, list) or len(data) != 2:
        raise ValueError("expected two exact workspaces")
    result = {}
    for row in data:
        cwd = row.get("cwd")
        label = "installed" if cwd == str(installed) else "bare" if cwd == str(bare) else None
        if not label or label in result:
            raise ValueError("unexpected discovery workspace")
        if not isinstance(row.get("skills"), list) or not isinstance(row.get("errors"), list):
            raise ValueError("invalid discovery result")
        targets = [s for s in row["skills"] if s.get("name") == TARGET]
        expected = installed / ".agents" / "skills" / TARGET / "SKILL.md"
        matched = (
            len(targets) == 1 and targets[0].get("scope") == "repo"
            and targets[0].get("enabled") is True
            and targets[0].get("path") == str(expected)
            and targets[0].get("description") == description
        ) if label == "installed" else not targets
        result[label] = {
            "target_count": len(targets),
            "expected_result": matched,
            "discovery_errors": len(row["errors"]),
        }
    return {
        "workspaces": result,
        "discovery_passed": all(v["expected_result"] and not v["discovery_errors"] for v in result.values()),
        "model_invoked": False,
        "automatic_activation": None,
        "precision": None,
        "recall": None,
    }


def discover(path, sha, codex):
    if os.name != "posix":
        raise ValueError("native probe currently validated on Linux only")
    path = path.resolve()
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha.lower():
        raise ValueError("skill ZIP digest mismatch")
    report = inspect(path)
    if report["errors"]:
        raise ValueError("skill ZIP structural errors")
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 32 * 1024 * 1024:
            raise ValueError("ZIP exceeds discovery fixture size bound")
        body = z.read(TARGET + "/SKILL.md").decode("utf-8")
        desc = re.search(r"^description:\s*(.+)$", body.split("---", 2)[1], re.M)
        if not desc:
            raise ValueError("description missing")
        with tempfile.TemporaryDirectory(prefix="pm-discovery-") as tmp:
            tmp = Path(tmp)
            home, codex_home, installed, bare = [tmp / n for n in ("home", "codex", "installed", "bare")]
            for d in (home, codex_home, installed, bare):
                d.mkdir()
            skill_root = installed / ".agents" / "skills"
            skill_root.mkdir(parents=True)
            z.extractall(skill_root)
            # Do not forward auth, proxy, custom config, plugin or app credentials.
            env = {"PATH": os.environ["PATH"], "HOME": str(home), "CODEX_HOME": str(codex_home),
                   "LANG": "C.UTF-8", "TMPDIR": str(tmp)}
            for cwd in (installed, bare):
                subprocess.run(["git", "init", "-q", str(cwd)], check=True, timeout=10, env=env)
            version = subprocess.run([codex, "--version"], capture_output=True, text=True, check=True, timeout=10,
                                     env=env, cwd=installed).stdout.strip()
            proc = subprocess.Popen([codex, "app-server", "--listen", "stdio://"], cwd=installed, env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True, encoding="utf-8", bufsize=1)
            messages = queue.Queue()

            def reader():
                for line in proc.stdout:
                    try:
                        messages.put(json.loads(line))
                    except ValueError:
                        continue

            waiter = threading.Thread(target=reader, daemon=True)
            waiter.start()

            def send(payload):
                proc.stdin.write(json.dumps(payload) + "\n")
                proc.stdin.flush()

            def receive(request_id):
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    try:
                        message = messages.get(timeout=max(0.01, deadline - time.monotonic()))
                    except queue.Empty:
                        break
                    if message.get("id") == request_id:
                        return message
                raise ValueError("app-server did not respond")

            try:
                send({"id": 1, "method": "initialize", "params": {
                    "clientInfo": {"name": "project-memory-discovery", "version": "1.0"},
                    "capabilities": {"experimentalApi": True}}})
                if "result" not in receive(1):
                    raise ValueError("app-server initialization failed")
                send({"method": "initialized"})
                send({"id": 2, "method": "skills/list", "params": {
                    "cwds": [str(installed), str(bare)], "forceReload": True}})
                result = summarize(receive(2), installed, bare, desc.group(1))
            finally:
                proc.terminate()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                waiter.join(1)
            return dict(result, evidence="native_repo_discovery", client=version,
                        zip_sha256=report["zip_sha256"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--skill-zip", required=True, type=Path)
    p.add_argument("--expect-sha256", required=True)
    p.add_argument("--codex", default="codex", help="Path/name of the already installed trusted CLI")
    a = p.parse_args()
    binary = shutil.which(a.codex)
    try:
        if binary is None:
            raise ValueError("Codex CLI unavailable")
        result = discover(a.skill_zip, a.expect_sha256, binary)
    except (ValueError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        # Report the exception type, not temporary directories or raw service output.
        print(json.dumps({"evidence": "unavailable", "error_type": type(exc).__name__,
                          "model_invoked": False, "automatic_activation": None}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["discovery_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
