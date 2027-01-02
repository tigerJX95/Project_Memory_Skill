"""Synthetic packages only. Never run the code in the fixture."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from check_skill import inspect


class DeliveryTests(unittest.TestCase):
    def check(self, omit=None, broken=None, legacy=False):
        files = {
            "LICENSE": "MIT",
            "SKILL.md": "---\nname: project-memory-skill\ndescription: test\n---\n",
            "scripts/project_memory.py": (
                "from localization import msg\nraise RuntimeError('must not execute')\n"
                + ("" if legacy else "def register():\n    from pm_flow import register\n")
            ),
            "scripts/localization.py": "msg = str",
        }
        if not legacy:
            files["scripts/pm_flow.py"] = "def register(): pass"
        if broken is not None:
            files["scripts/pm_flow.py"] = broken
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.zip"
            with zipfile.ZipFile(path, "w") as z:
                for name, content in files.items():
                    if name != omit:
                        z.writestr("project-memory-skill/" + name, content)
            return inspect(path)

    def test_no_execution(self):
        self.assertEqual(self.check()["errors"], [])

    def test_missing_helpers(self):
        for name in ("project_memory", "localization", "pm_flow"):
            path = "scripts/" + name + ".py"
            with self.subTest(path=path):
                self.assertIn("missing " + path, self.check(omit=path)["errors"])

    def test_broken_helpers(self):
        for data in ("  ", "# placeholder", "def broken(", b"\xff"):
            with self.subTest(data=data):
                self.assertIn("invalid scripts/pm_flow.py", self.check(broken=data)["errors"])

    def test_older_package_without_flow(self):
        self.assertEqual(self.check(legacy=True)["errors"], [])
