"""Guard the two files copied verbatim into the standalone Beads guide."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class BeadsStarterTests(unittest.TestCase):
    def test_starter_matches_the_files_used_by_beads_init(self):
        guide = (ROOT / "docs/development/adopt-beads.md").read_text()
        for name, language in (("PRIME.md", "md"), ("config.yaml", "yaml")):
            with self.subTest(name=name):
                path = f".beads/{name}"
                block = f"```{language}\n{(ROOT / path).read_text()}```\n"
                self.assertEqual(guide.count(block), 1, f"Refresh {path} in adopt-beads.md")
