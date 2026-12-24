import unittest
from pathlib import Path
from native_discovery import summarize


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.installed = Path("/fiction/with")
        self.bare = Path("/fiction/bare")
        self.target = {"name": "project-memory-skill", "scope": "repo", "enabled": True,
                       "path": str(self.installed / ".agents/skills/project-memory-skill/SKILL.md"),
                       "description": "expected"}
        self.response = {"result": {"data": [
            {"cwd": str(self.installed), "skills": [self.target], "errors": []},
            {"cwd": str(self.bare), "skills": [], "errors": []}]}}

    def result(self):
        return summarize(self.response, self.installed, self.bare, "expected")

    def test_positive_and_control(self):
        result = self.result()
        self.assertTrue(result["discovery_passed"])
        self.assertFalse(result["model_invoked"])
        self.assertIsNone(result["automatic_activation"])
        self.assertIsNone(result["precision"])

    def test_global_skill_contamination(self):
        self.response["result"]["data"][1]["skills"] = [dict(self.target, scope="user")]
        self.assertFalse(self.result()["discovery_passed"])

    def test_wrong_description_or_scope(self):
        self.target["description"] = "different"
        self.assertFalse(self.result()["discovery_passed"])
        self.target["description"] = "expected"
        self.target["scope"] = "user"
        self.assertFalse(self.result()["discovery_passed"])

    def test_failed_or_duplicate_workspace(self):
        self.response["result"]["data"][1]["cwd"] = str(self.installed)
        with self.assertRaises(ValueError):
            self.result()
        self.response = {"error": {"message": "unavailable"}}
        with self.assertRaises(ValueError):
            self.result()
