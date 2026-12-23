from __future__ import annotations

import json
import unittest
from pathlib import Path

from irpf_local import __version__

ROOT = Path(__file__).resolve().parents[1]


class PluginManifestTests(unittest.TestCase):
    def test_plugin_manifests_and_version_alignment(self) -> None:
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "0.3.0"', pyproject)
        self.assertEqual(__version__, "0.3.0")

        for relative in (".codex-plugin/plugin.json", ".claude-plugin/plugin.json"):
            path = ROOT / relative
            self.assertTrue(path.is_file(), relative)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["name"], "irpf-local")
            self.assertEqual(payload["version"], "0.3.0")
            self.assertEqual(payload["license"], "MIT")
            self.assertTrue(payload["description"])
            self.assertEqual(payload["skills"], "./skills/")

        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("irpf-local", agents)
        self.assertIn("irpf-local pgd", agents)
        self.assertIn("offline", agents)
        skill = (ROOT / "skills" / "irpf-local" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("python -m irpf_local pgd", skill)

    def test_plugin_json_has_no_runtime_dependencies_claim(self) -> None:
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("dependencies = []", pyproject)
        self.assertIn('requires-python = ">=3.11"', pyproject)


if __name__ == "__main__":
    unittest.main()
