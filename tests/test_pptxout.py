import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "azure-architecture-diagram"
                        / "scripts"))

from PIL import Image as PILImage
from pptx import Presentation

from azdiagram import pptxout
from azdiagram.scene import Badge, Edge, Image, Rect, Scene, Swatch, Text
from azdiagram.style import make_theme

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "svg": pptxout.SVG_NS}


class SyntheticIcon:
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><circle cx="16" cy="16" r="10"/></svg>'

    def get(self, key):
        return self.svg


def fallback(jobs, scale, transparent=False):
    if not transparent:
        raise AssertionError("icon fallbacks must preserve transparency")
    for _, path, w, h in jobs:
        PILImage.new("RGBA", (w, h), (0, 0, 0, 0)).save(path)
    return {}


def scene():
    sc = Scene("main", "Synthetic export", 400, 300, make_theme(style="reference"), "Test title", "Test scope")
    sc.add(Rect("node", 20, 40, 120, 80, "#FFFFFF", "#16191F", radius=8))
    sc.add(Text("label", 34, 75, "Source label", 14, "#16191F", runs=[("Source ", True), ("label", False)]))
    sc.add(Image("icon", 200, 40, 32, "synthetic"))
    sc.add(Edge("flow", [(232, 56), (280, 56), (280, 150), (140, 150)],
                "#16191F", 1.6, "16 6", "icon", "node", arrow="end"))
    sc.add(Badge("badge", 260, 130, "1", "#16191F"))
    sc.add(Swatch("legend", 20, 80, 240, "#16191F", 1.6, "16 6"))
    return sc


class PowerPointTests(unittest.TestCase):
    def export(self, scenes):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "test.pptx"
        with patch("azdiagram.png.render", side_effect=fallback):
            pptxout.write(scenes, SyntheticIcon(), path)
        return path

    def test_native_text_and_routes_and_svg_fallback_are_preserved(self):
        path = self.export([scene()])
        deck = Presentation(path)
        self.assertEqual(len(deck.slides), 1)
        shapes = {s.name: s for s in deck.slides[0].shapes}
        self.assertEqual(shapes["label"].text, "Source label")
        self.assertEqual([r.font.bold for r in shapes["label"].text_frame.paragraphs[0].runs], [True, False])
        self.assertIn("Review Learn", deck.slides[0].notes_slide.notes_text_frame.text)
        with ZipFile(path) as z:
            xml = ET.fromstring(z.read("ppt/slides/slide1.xml"))
            flow = next(s for s in xml.findall(".//p:sp", NS)
                        if s.find("p:nvSpPr/p:cNvPr", NS).get("name") == "flow:0")
            self.assertIsNotNone(flow.find("p:spPr/a:custGeom", NS))
            points = flow.findall(".//a:path/*/a:pt", NS)
            self.assertEqual(len(points), 4)
            self.assertEqual(points[0].get("y"), points[1].get("y"))
            self.assertEqual(points[1].get("x"), points[2].get("x"))
            self.assertLess(int(points[3].get("x")), int(points[2].get("x")))
            self.assertIsNotNone(flow.find("p:spPr/a:ln/a:tailEnd", NS))
            self.assertIsNotNone(flow.find("p:spPr/a:ln/a:custDash", NS))
            self.assertIsNotNone(flow.find("p:spPr/a:effectLst", NS))
            self.assertEqual(len(xml.findall(".//svg:svgBlip", NS)), 1)
            self.assertEqual(sum(n.endswith(".png") for n in z.namelist()), 1)
            vector = next(n for n in z.namelist() if n.endswith(".svg"))
            self.assertEqual(z.read(vector), SyntheticIcon.svg)

    def test_mixed_canvas_pages_share_size_without_distortion(self):
        first, second = scene(), scene()
        second.page_id, second.width, second.height = "small", 200, 150
        path = self.export([first, second])
        deck = Presentation(path)
        self.assertEqual(len(deck.slides), 2)
        self.assertAlmostEqual(deck.slide_width / deck.slide_height, 4 / 3)
        a, b = deck.slides[0].shapes[0], deck.slides[1].shapes[0]
        self.assertEqual((a.width, a.height), (b.width, b.height))
        self.assertGreater(b.left, a.left)
        self.assertGreater(b.top, a.top)

    def test_crossing_gap_has_only_one_arrow_on_last_piece(self):
        sc = scene()
        sc.of(Edge)[0].gaps = [(280, 100)]
        path = self.export([sc])
        with ZipFile(path) as z:
            xml = ET.fromstring(z.read("ppt/slides/slide1.xml"))
            flows = [s for s in xml.findall(".//p:sp", NS)
                     if s.find("p:nvSpPr/p:cNvPr", NS).get("name").startswith("flow:")]
            self.assertEqual(len(flows), 2)
            self.assertIsNone(flows[0].find(".//a:tailEnd", NS))
            self.assertIsNotNone(flows[1].find(".//a:tailEnd", NS))

    def test_invalid_direction_is_rejected(self):
        sc = scene()
        sc.of(Edge)[0].arrow = "both"
        with self.assertRaisesRegex(ValueError, "source to target"):
            self.export([sc])


if __name__ == "__main__":
    unittest.main()
