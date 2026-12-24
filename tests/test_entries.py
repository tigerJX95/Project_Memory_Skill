"""CLI regression coverage for reviewed project entries; all fixtures are synthetic."""
import hashlib
import json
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
                                 "--project", project, *map(str, args)], capture_output=True,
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
