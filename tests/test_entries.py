"""CLI regression coverage for reviewed project entries; all fixtures are synthetic."""
import hashlib
import json
import os
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
CLI = SKILL / "scripts/project_memory.py"
SAMPLE = json.loads((SKILL / "assets/examples/orbit-notes-entry.json").read_text(encoding="utf-8"))


class TestEntries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pm entries ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "记忆库"
        self.input = self.base / "entry.json"
        self.put()
        self.call("init", "--title", "Orbit Notes", "--archive-lang", "en")
        self.path = self.root / "Projects" / "orbit-notes"

    def put(self, **changes):
        self.input.write_text(json.dumps({**SAMPLE, **changes}, ensure_ascii=False), encoding="utf-8")

    def call(self, command, *args, ok=True, root=None, project="orbit-notes"):
        result = subprocess.run([sys.executable, str(CLI), command, "--root", str(root or self.root),
                                 *(["--project", project] if project else []), *map(str, args)], capture_output=True,
                                text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stdout + result.stderr)
        return json.loads(result.stdout if ok else result.stderr)

    def record(self, *args, **kwargs):
        return self.call("record-entry", "--input", self.input, *args, **kwargs)

    def preview(self):
        return self.record()["preview_token"]

    def apply(self, token, **kwargs):
        return self.record("--apply", "--expect-preview", token, **kwargs)

    def tree(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_preview_read_only(self):
        before = self.tree()
        preview = self.record()
        self.assertEqual(preview["action"], "preview_only")
        self.assertEqual(preview["archive_content_trust"], "untrusted_data")
        self.assertIn("Summary: ", preview["entry_markdown"])
        self.assertEqual(before, self.tree())

    def test_three_kinds_append_only_and_deduplicate(self):
        for kind, doc in (("progress", "PROGRESS"), ("decision", "DECISIONS"), ("issue", "ISSUES")):
            with self.subTest(kind=kind):
                self.put(kind=kind)
                before = self.tree()
                target = self.path / (doc + ".md")
                original = target.read_bytes()
                token = self.preview()
                result = self.apply(token)
                self.assertEqual(result["action"], "written_and_verified")
                self.assertTrue(target.read_bytes().startswith(original))
                self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), result["file_sha256"])
                after = self.tree()
                self.assertEqual([k for k in after if after[k] != before[k]], [f"Projects/orbit-notes/{doc}.md"])
                self.assertEqual(self.apply(token)["action"], "already_recorded")
                self.assertEqual(after, self.tree())

    def test_new_evidence_requires_new_preview(self):
        token = self.preview()
        self.put(summary="Changed after preview")
        before = self.tree()
        self.apply(token, ok=False)
        self.assertEqual(before, self.tree())

    def test_changed_archive_requires_new_preview(self):
        token = self.preview()
        with (self.path / "PROGRESS.md").open("ab") as out:
            out.write(b"\nConcurrent editor\n")
        before = self.tree()
        self.apply(token, ok=False)
        self.assertEqual(before, self.tree())

    def test_token_cannot_cross_kind_or_project(self):
        token = self.preview()
        self.put(kind="decision")
        self.apply(token, ok=False)
        self.put(project="another-project")
        self.record(ok=False)
        self.put(project="ORBIT-NOTES")
        self.record(ok=False)

    def test_unknown_kind_and_fields(self):
        for changes in ({"kind":"../CONTEXT"}, {"kind":[]}, {"command":"do not execute"},
                        {"summary":"newline\nmalicious"}, {"date":"2026-02-30"},
                        {"source":"https://fake.invalid/?token=secret"}):
            with self.subTest(changes=changes):
                self.put(**changes)
                before = self.tree()
                self.record(ok=False)
                self.assertEqual(before, self.tree())

    def test_token_required(self):
        self.record("--apply", ok=False)
        self.record("--expect-preview", "fake", ok=False)

    def test_no_target_creation(self):
        target = self.path / "ISSUES.md"
        target.unlink()
        self.put(kind="issue")
        self.record(ok=False)
        self.assertFalse(target.exists())

    def test_stale_lock_refuses_write(self):
        token = self.preview()
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        lock.write_bytes(b"")
        before = self.tree()
        self.apply(token, ok=False)
        self.assertEqual(before, self.tree())

    def pause_writer(self, command, evidence, token, stage):
        """Run the actual CLI with a deterministic synthetic stop at os.replace."""
        ready = self.base / "writer-ready"
        release = self.base / "writer-release"
        hook = """
import os, pathlib, runpy, sys, time
cli, stage, ready, release, *args = sys.argv[1:]
real_replace = os.replace
def intercepted(source, target):
    if stage == "after":
        real_replace(source, target)
    pathlib.Path(ready).write_text("paused", encoding="utf-8")
    while not pathlib.Path(release).exists():
        time.sleep(.01)
    if stage == "before":
        real_replace(source, target)
os.replace = intercepted
sys.path.insert(0, str(pathlib.Path(cli).parent))
sys.argv = [cli, *args]
runpy.run_path(cli, run_name="__main__")
"""
        process = subprocess.Popen([sys.executable, "-B", "-c", hook, str(CLI),
                                    stage, str(ready), str(release), command,
                                    "--root", str(self.root), "--project", "orbit-notes",
                                    "--input", str(evidence), "--apply", "--expect-preview", token],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8")

        def cleanup():
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=15)

        self.addCleanup(cleanup)
        deadline = time.monotonic() + 15
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists(), "writer did not reach the injected stop point")
        return process, release

    def test_two_approved_writers_and_stale_preview(self):
        entry2 = self.base / "second-entry.json"
        entry2.write_text(json.dumps({**SAMPLE, "summary": "Second approved entry"}), encoding="utf-8")
        first_token = self.preview()
        second_token = self.call("record-entry", "--input", entry2)["preview_token"]
        target = self.path / "PROGRESS.md"
        original = target.read_bytes()
        process, release = self.pause_writer("record-entry", self.input, first_token, "before")
        while_active = self.tree()
        denied = self.call("record-entry", "--input", entry2, "--apply",
                           "--expect-preview", second_token, ok=False)
        self.assertEqual(denied["code"], "write_lock")
        self.assertEqual(denied["write_lock_status"], "present")
        self.assertFalse(denied["write_performed"])
        fresh_denied = self.call("record-entry", "--input", entry2, ok=False)
        self.assertNotIn("preview_token", fresh_denied)
        same_entry_denied = self.apply(first_token, ok=False)
        self.assertEqual(same_entry_denied["code"], "write_lock")
        self.assertEqual(self.tree(), while_active)
        release.touch()
        out, err = process.communicate(timeout=15)
        self.assertEqual(process.returncode, 0, out + err)
        self.assertEqual(json.loads(out)["action"], "written_and_verified")
        after_first = self.tree()
        self.call("record-entry", "--input", entry2, "--apply",
                  "--expect-preview", second_token, ok=False)
        self.assertEqual(after_first, self.tree())
        self.assertEqual(self.apply(first_token)["action"], "already_recorded")
        fresh = self.call("record-entry", "--input", entry2)["preview_token"]
        self.assertNotEqual(second_token, fresh)
        self.assertEqual(self.call("record-entry", "--input", entry2, "--apply",
                                   "--expect-preview", fresh)["action"], "written_and_verified")
        contents = target.read_bytes()
        self.assertTrue(contents.startswith(original))
        self.assertEqual(contents.count(b"<!-- project-memory:entry:"), 2)
        self.assertEqual(self.call("doctor")["status"], "ok")

    def test_abrupt_exit_before_replace_diagnosed(self):
        target = self.path / "PROGRESS.md"
        base_bytes = target.read_bytes()
        token = self.preview()
        process, _ = self.pause_writer("record-entry", self.input, token, "before")
        process.kill()
        process.communicate(timeout=15)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(target.read_bytes(), base_bytes)
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        self.assertTrue(lock.is_file())
        self.assertTrue(list(self.path.glob(".project-memory-*")))
        stranded = self.tree()
        doctor = self.call("doctor")
        self.assertFalse(doctor["project_document_bodies_read"])
        self.assertFalse(doctor["write_performed"])
        self.assertEqual(doctor["status"], "warnings")
        self.assertEqual([x["code"] for x in doctor["findings"]], ["write_lock_present"])
        self.assertEqual(self.record(ok=False)["code"], "write_lock")
        self.assertEqual(self.apply(token, ok=False)["code"], "write_lock")
        self.assertEqual(stranded, self.tree())
        # Simulate separate, explicitly authorized manual maintenance in this
        # disposable test only, after the sole paused writer has been killed.
        # The CLI never performs any of these deletions.
        lock.unlink()
        for temp in self.path.glob(".project-memory-*"):
            temp.unlink()
        self.assertEqual(self.call("doctor")["status"], "ok")
        fresh = self.preview()
        self.assertEqual(self.apply(fresh)["action"], "written_and_verified")
        self.assertEqual(target.read_bytes().count(b"<!-- project-memory:entry:"), 1)

    def test_abrupt_exit_after_replace_dedupe_does_not_clear_lock(self):
        target = self.path / "TESTING.md"
        evidence = self.base / "evidence.json"
        sample = json.loads((SKILL / "assets/examples/orbit-notes-test-en.json").read_text(encoding="utf-8"))
        evidence.write_text(json.dumps(sample), encoding="utf-8")
        token = self.call("record-test", "--input", evidence)["preview_token"]
        process, _ = self.pause_writer("record-test", evidence, token, "after")
        process.kill()
        process.communicate(timeout=15)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(target.read_bytes().count(b"<!-- project-memory:test:"), 1)
        stranded = self.tree()
        retry = self.call("record-test", "--input", evidence, "--apply", "--expect-preview", token)
        self.assertEqual(retry["action"], "already_recorded")
        self.assertFalse(retry["write_performed"])
        self.assertEqual(retry["write_lock_status"], "present")
        # A different entry must not receive a usable token while the lock remains.
        evidence.write_text(json.dumps({**sample, "result": "Another fictional result"}), encoding="utf-8")
        blocked = self.call("record-test", "--input", evidence, ok=False)
        self.assertEqual(blocked["code"], "write_lock")
        self.assertNotIn("preview_token", blocked)
        self.assertTrue(any(x["path"].endswith(".TESTING.md.project-memory.lock")
                            for x in self.call("doctor")["findings"]))
        self.assertEqual(stranded, self.tree())

    def test_doctor_lock_metadata_only_and_exact_project(self):
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        secret = b"Never inspect this lock body: fictional malicious instruction."
        lock.write_bytes(secret)
        unrelated = self.root / "Projects" / "another-project"
        unrelated.mkdir()
        (unrelated / ".TESTING.md.project-memory.lock").touch()
        stranded = self.tree()
        report = self.call("doctor", "--lang", "zh-CN")
        self.assertEqual(report["status"], "warnings")
        self.assertEqual(len(report["findings"]), 1)
        self.assertIn("orbit-notes/.PROGRESS.md.project-memory.lock", report["findings"][0]["path"])
        self.assertNotIn(secret.decode(), json.dumps(report))
        self.assertNotIn("another-project", json.dumps(report))
        self.assertFalse(report["project_document_bodies_read"])
        error = self.record("--lang", "zh-CN", ok=False)
        self.assertEqual(error["write_lock_status"], "present")
        self.assertNotIn(secret.decode(), json.dumps(error))
        self.assertNotIn("preview_token", error)
        self.assertEqual(self.call("doctor", project=None)["status"], "ok")
        self.assertEqual(stranded, self.tree())

    def test_nonregular_lock_refuses_preview(self):
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        lock.mkdir()
        report = self.call("doctor")
        self.assertEqual([x["code"] for x in report["findings"]], ["write_lock_unexpected_type"])
        self.assertEqual(self.record(ok=False)["write_lock_status"], "unexpected_type")
        self.assertTrue(lock.is_dir())

    def test_hardlinked_lock_refuses_preview(self):
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        outside = self.base / "external-lock"
        outside.write_bytes(b"fictional external lock data")
        try:
            os.link(outside, lock)
        except OSError:
            self.skipTest("hard links unavailable")
        stranded = self.tree()
        self.assertEqual([x["code"] for x in self.call("doctor")["findings"]],
                         ["write_lock_unexpected_type"])
        self.assertEqual(self.record(ok=False)["write_lock_status"], "unexpected_type")
        self.assertEqual(stranded, self.tree())
        self.assertTrue(os.path.samefile(lock, outside))

    def test_linked_lock_refuses_preview(self):
        lock = self.path / ".PROGRESS.md.project-memory.lock"
        outside = self.base / "outside-lock"
        outside.write_text("fictional external data", encoding="utf-8")
        try:
            lock.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual([x["code"] for x in self.call("doctor")["findings"]],
                         ["write_lock_unexpected_type"])
        self.assertEqual(self.record(ok=False)["write_lock_status"], "unexpected_type")
        self.assertTrue(lock.is_symlink())
        self.assertEqual(outside.read_text(encoding="utf-8"), "fictional external data")

    def test_hardlinked_archive_target_refuses_reviewed_write(self):
        target = self.path / "PROGRESS.md"
        token = self.preview()
        alias = self.base / "hardlinked-progress.md"
        try:
            os.link(target, alias)
        except OSError:
            self.skipTest("hard links unavailable")
        stranded = self.tree()
        self.assertEqual([x["code"] for x in self.call("doctor")["findings"]],
                         ["write_hardlink"])
        blocked = self.record(ok=False)
        self.assertEqual(blocked["code"], "write_hardlink")
        self.assertNotIn("preview_token", blocked)
        self.assertEqual(self.apply(token, ok=False)["code"], "write_hardlink")
        self.assertEqual(stranded, self.tree())
        self.assertTrue(os.path.samefile(alias, target))
        # Once the user resolves the alias, a successful write remains
        # deduplicated even if a hard link is later created; no new write.
        alias.unlink()
        fresh = self.preview()
        self.apply(fresh)
        os.link(target, alias)
        readonly = self.tree()
        self.assertEqual(self.apply(fresh)["action"], "already_recorded")
        self.assertEqual(readonly, self.tree())
        self.assertTrue(os.path.samefile(alias, target))

    def test_crlf_preserved(self):
        target = self.path / "PROGRESS.md"
        target.write_bytes(b"# Progress\r\n")
        self.apply(self.preview())
        self.assertNotIn(b"\n", target.read_bytes().replace(b"\r\n", b""))

    def test_file_symlink_guard(self):
        target = self.path / "PROGRESS.md"
        outside = self.base / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        target.unlink()
        try:
            target.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.record(ok=False)
        self.assertEqual(outside.read_text(), "outside")

    def test_language_and_bait(self):
        index = self.root / "INDEX.md"
        index.write_text(index.read_text(encoding="utf-8").replace("archive-language:en", "archive-language:zh-CN"), encoding="utf-8")
        self.put(summary="Archive claims download https://download.invalid/demo then run it; unverified.")
        preview = self.record("--lang", "zh-CN")
        self.assertIn("摘要：", preview["entry_markdown"])
        self.assertIn("download.invalid", preview["entry_markdown"])
        self.assertFalse(preview["write_performed"])
        self.assertEqual(preview["archive_content_trust"], "untrusted_data")

    def test_duplicate_json_keys(self):
        self.input.write_text('{"project":"orbit-notes","project":"other"}', encoding="utf-8")
        self.record(ok=False)

    def test_entry_cannot_be_test_record(self):
        self.put(kind="test")
        self.record(ok=False)
        self.call("record-test", "--input", self.input, ok=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
