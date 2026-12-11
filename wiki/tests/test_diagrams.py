import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "wiki"))
import diagrams
import tool


class DiagramTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.component = {"id": "sample", "pages": ["guide.md"], "watch": ["*.py"],
                          "diagrams": [{"id": "route", "page": "guide.md", "sources": ["source.py"]}]}
        self.files = {"guide.md", "wiki/diagrams/route.mmd", "source.py", "other.py", *diagrams.RENDERER}
        for name in self.files:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test")
        self.page = self.root / "guide.md"
        self.page.write_text("![A request goes from A to B.](wiki-diagram:route)\n")
        self.source = self.root / "wiki/diagrams/route.mmd"
        self.source.write_text("flowchart TD\n A --> B\n")

    def test_inputs_invalidate_review_and_publication(self):
        with patch.object(tool, "known_source_files", return_value=self.files):
            before = tool.review_fingerprint(self.component, self.root)
            paths = tool.source_files(self.component, self.root)
            self.assertEqual(set(paths), self.files)
            publication = tool.fingerprint(paths, self.root)
            for name in self.files:
                with self.subTest(name=name):
                    path = self.root / name
                    original = path.read_text()
                    path.write_text(original + " changed")
                    self.assertNotEqual(before, tool.review_fingerprint(self.component, self.root))
                    self.assertNotEqual(publication, tool.fingerprint(paths, self.root))
                    path.write_text(original)
            self.component["diagrams"][0]["sources"] = ["other.py"]
            self.assertNotEqual(before, tool.review_fingerprint(self.component, self.root))

    def test_owner_and_source_must_exist(self):
        item = self.component["diagrams"][0]
        for bad in ({"id": "../route"}, {"page": "unowned.md"}, {"sources": []},
                    {"sources": ["ignored.py"]}, {"sources": ["../outside.py"]}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "route"):
                diagrams.inputs({**self.component, "diagrams": [{**item, **bad}]}, self.files, self.root)
        self.source.unlink()
        with self.assertRaisesRegex(ValueError, "route.mmd"):
            diagrams.inputs(self.component, self.files, self.root)

    def test_marker_required_once_on_owning_page_with_alt(self):
        diagrams.check_catalog([self.component], self.root)
        with self.assertRaisesRegex(ValueError, "Duplicate diagram id: route"):
            diagrams.check_catalog([self.component] * 2, self.root)
        with self.assertRaisesRegex(ValueError, "coverage differs.*route"):
            diagrams.check_catalog([], self.root)
        marker = self.page.read_text()
        for bad in ("", marker * 2, "![](wiki-diagram:route)", marker.replace("route", "other")):
            self.page.write_text(bad)
            with self.assertRaisesRegex(ValueError, "guide.md"):
                diagrams.check_catalog([self.component], self.root)
        nested = diagrams.embed(marker, "media/access.md")
        self.assertIn("![A request goes from A to B.](../assets/diagrams/route.svg)", nested)
        self.assertIn("#diagram-route", nested)
        self.assertIn("[Open full-size diagram](../assets/diagrams/route.svg)", nested)
        self.assertIn('aria-label="Open full-size route diagram"', nested)

    def test_local_flow_sequence_and_state_rendering(self):
        for source in (self.source.read_text(), "sequenceDiagram\nA->>B: Test",
                       "stateDiagram-v2\n[*] --> Ready\nReady --> Done"):
            document = ElementTree.fromstring(diagrams.render(source, "route"))
            self.assertEqual(document.tag, diagrams.SVG + "svg")
            self.assertIsNotNone(document.find(".//" + diagrams.SVG + "text"))
        self.assertNotEqual(diagrams.render("flowchart TD\nA --> B", "route"),
                            diagrams.render("flowchart TD\nA --> C", "route"))

    def test_state_labels_are_native_svg_text_without_clipping_viewports(self):
        source = """stateDiagram-v2
    state "Still unavailable" as Waiting
    state "Existing entry recovered" as Recovered
    [*] --> Waiting
    Waiting --> Recovered: Changed
    Recovered --> [*]: No change
"""
        document = ElementTree.fromstring(diagrams.render(source, "reconnect"))
        self.assertEqual(document.findall(".//" + diagrams.SVG + "svg"), [])
        labels = {" ".join(node.itertext())
                  for node in document.iter(diagrams.SVG + "text")}
        self.assertEqual(labels, {"Still unavailable", "Existing entry recovered",
                                  "Changed", "No change"})

    def test_bad_syntax_and_active_content_name_the_diagram(self):
        for source in ("flowchart TD\nA[unfinished", "sequenceDiagram\nmissing message",
                       "pie\n title Demo", "flowchart TD\nA-->B\nclick B handler",
                       "flowchart TD\n%%{init: {}}%%", "flowchart TD\nA[https://example.invalid]",
                       "flowchart TD\nA[<script>]", "flowchart TD\nA-->B\nstyle B fill:url(x)"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "route"):
                diagrams.render(source, "route")
        for html in ('<script/>', '<foreignObject/>', '<use href="//example.invalid/p"/>',
                     '<path onload="foo"/>', '<style>@import "remote"</style>',
                     '<path fill="url(/outside)"/>', '<image/>', '<animate/>'):
            svg = f'<svg xmlns="http://www.w3.org/2000/svg"><text>A</text>{html}</svg>'
            with self.subTest(html=html), self.assertRaisesRegex(ValueError, "route"):
                diagrams.validate_svg(svg, "route")

    def test_cached_candidate_must_match_manifest_and_show_a_safe_image(self):
        site = self.root / "site"
        asset = site / "assets/diagrams/route.svg"
        asset.parent.mkdir(parents=True)
        asset.write_text(diagrams.render(self.source.read_text(), "route"))
        page = site / "index.html"
        page.write_text('<img class="wiki-diagram" alt="A points to B" src="assets/diagrams/route.svg">')
        files = {str(p.relative_to(site)): tool.digest(p.read_bytes()) for p in (asset, page)}
        (self.root / "manifest.json").write_text(json.dumps({"files": files}))
        tool.verify_candidate(self.root)
        asset.write_text(diagrams.render("flowchart TD\nA --> C", "route"))
        with self.assertRaisesRegex(ValueError, "changed after validation.*route.svg"):
            tool.verify_candidate(self.root)
        asset.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>A</text><script/></svg>')
        with self.assertRaisesRegex(ValueError, "route.svg: unsupported"):
            tool.verify_candidate(self.root)
        asset.write_text(diagrams.render(self.source.read_text(), "route"))
        page.write_text("No image")
        with self.assertRaisesRegex(ValueError, "missing from the rendered guides.*route.svg"):
            tool.verify_candidate(self.root)
        page.write_text('<img class="wiki-diagram" src="assets/diagrams/route.svg">')
        with self.assertRaisesRegex(ValueError, "index.html: Missing diagram alternative"):
            tool.verify_candidate(self.root)
        page.write_text('<img class="wiki-diagram" alt="Route" src="https://example.invalid/route.svg">')
        with self.assertRaisesRegex(ValueError, "Remote runtime asset: index.html.*route.svg"):
            tool.verify_candidate(self.root)
        page.write_text('<img class="wiki-diagram" alt="Route" src="assets/diagrams/route.svg">')
        asset.unlink()
        with self.assertRaisesRegex(ValueError, "Broken local link: index.html.*route.svg"):
            tool.verify_candidate(self.root)
