import importlib
from pathlib import Path
import tomllib
import unittest


class DistributionTests(unittest.TestCase):
    def test_command_and_database_extra_match_source_tree(self):
        root = Path(__file__).resolve().parents[1]
        meta = tomllib.loads((root / "pyproject.toml").read_text())["project"]
        from latch import __version__
        self.assertEqual(meta["version"], __version__)
        module, name = meta["scripts"]["latch"].split(":")
        self.assertTrue(callable(getattr(importlib.import_module(module), name)))
        expected = (root / "requirements-neon.txt").read_text().splitlines()
        self.assertEqual(meta["optional-dependencies"]["neon"],
                         [line for line in expected if line and not line.startswith("#")])
        self.assertEqual(meta["dependencies"], [])
