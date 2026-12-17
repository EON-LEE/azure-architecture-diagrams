import math
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "azure-architecture-diagram"
                        / "scripts"))

from azdiagram import build, drawio, svgout, textfit, validate  # noqa: E402
from azdiagram.route import route  # noqa: E402
from azdiagram.scene import Badge, Edge, Rect, Scene, Text  # noqa: E402
from azdiagram.style import make_theme  # noqa: E402


class EmptyIcons:
    def get(self, *args, **kwargs):
        raise AssertionError("this fixture must not load icons")


def small_page(step, badge_number=1, arrow=None):
    edge = {"id": "request", "from": "source", "to": "target"}
    if arrow is not None:
        edge["arrow"] = arrow
    return {
        "id": "main",
        "title": "Synthetic flow",
        "canvas": {"width": 900, "height": 640},
        "nodes": [
            {"id": "source", "type": "glyph", "x": [180, 260], "y": [250, 300], "title": "External source"},
            {"id": "target", "type": "glyph", "x": [420, 500], "y": [250, 300], "title": "Azure target"},
        ],
        "edges": [edge],
        "badges": [{"n": badge_number, "edge": "request"}],
        "panel": {
            "box": [650, 0, 900, 640],
            "steps": [step],
            "legend": "none",
        },
    }


class RouteTests(unittest.TestCase):
    def test_unaligned_default_route_uses_clear_orthogonal_elbow(self):
        theme = make_theme(style="reference")
        sc = Scene("main", "test", 120, 100, theme)
        sc.boxes.update(source=(10, 10, 30, 30), target=(70, 50, 90, 70), blocker=(40, 25, 60, 55))
        sc.kind.update(source="node", target="node", blocker="node")
        sc.parent.update(source=None, target=None, blocker=None)

        edge = route(sc, theme, {"id": "flow", "from": "source", "to": "target"}, float)

        self.assertEqual(len(edge.points), 3)
        self.assertTrue(all(p[0] == q[0] or p[1] == q[1] for p, q in zip(edge.points, edge.points[1:])))
        self.assertFalse(any(
            (p[0] == q[0] and 38 < p[0] < 62 and min(p[1], q[1]) < 57 and max(p[1], q[1]) > 23)
            or (p[1] == q[1] and 23 < p[1] < 57 and min(p[0], q[0]) < 62 and max(p[0], q[0]) > 38)
            for p, q in zip(edge.points, edge.points[1:])
        ))

    def test_non_end_arrow_is_rejected(self):
        for arrow in ("start", "both", "none"):
            with self.subTest(arrow=arrow):
                theme = make_theme(style="reference")
                sc = Scene("main", "test", 120, 100, theme)
                sc.boxes.update(source=(10, 10, 30, 30), target=(70, 10, 90, 30))
                sc.kind.update(source="node", target="node")
                sc.parent.update(source=None, target=None)
                with self.assertRaisesRegex(ValueError, "from.*to"):
                    route(sc, theme, {"id": "flow", "from": "source", "to": "target", "arrow": arrow}, float)

    def test_default_label_moves_off_a_group_border(self):
        theme = make_theme(style="reference")
        sc = Scene("main", "test", 400, 120, theme)
        sc.boxes.update(source=(0, 40, 40, 60), group=(100, 0, 300, 100), target=(160, 40, 200, 60))
        sc.kind.update(source="node", group="group", target="node")
        sc.parent.update(source=None, group=None, target="group")

        edge = route(sc, theme, {"id": "flow", "from": "source", "to": "target", "label": "HTTPS"}, float)
        label = next(t for t in sc.of(Text) if t.id == edge.label_id)
        x, y, w, h = textfit.ink_box(label.text, label.x, label.y, label.size, label.bold, label.anchor)

        self.assertNotEqual(label.x, 100)
        self.assertTrue(x + w <= 100 or x >= 100, f"label spans {x:.1f}..{x + w:.1f} across x=100")


class ValidationTests(unittest.TestCase):
    def test_duplicate_badge_numbers_are_not_hidden_by_set_comparison(self):
        page = small_page({"n": 1, "text": "first step", "edges": ["request"]})
        page["panel"]["steps"].append({"n": 2, "text": "second step", "edges": ["request"]})
        page["badges"].append({"n": 1, "edge": "request"})
        sc = build.build_page(page, EmptyIcons())

        findings = validate.validate(sc)
        issue = next(f for f in findings if f["code"] == "steps-badges")

        self.assertIn("duplicate diagram badges ['1']", issue["message"])
        self.assertIn("steps without badges ['2']", issue["message"])

    def test_step_edge_reference_must_exist(self):
        page = small_page({"n": 1, "text": "step", "edges": ["missing"]})

        with self.assertRaisesRegex(ValueError, "unknown edge IDs"):
            build.build_page(page, EmptyIcons())

    def test_missing_step_mapping_is_reported_as_unverified(self):
        sc = build.build_page(small_page({"n": 1, "text": "unmapped step"}), EmptyIcons())

        findings = validate.validate(sc)

        self.assertIn("step-flow-unmapped", {f["code"] for f in findings})
        self.assertIn("review-scope", {f["code"] for f in findings})

    def test_mapped_step_requires_its_badge_on_a_mapped_edge(self):
        page = small_page({"n": 1, "text": "step", "edges": ["request"]}, badge_number=2)
        sc = build.build_page(page, EmptyIcons())

        findings = validate.validate(sc)

        self.assertIn("step-flow-badge", {f["code"] for f in findings})

    def test_iconless_glyph_is_rendered_as_a_neutral_node(self):
        sc = build.build_page(small_page({"n": 1, "text": "step", "edges": ["request"]}), EmptyIcons())
        node = next(item for item in sc.of(Rect) if item.id == "source")

        self.assertEqual(node.fill, "#FFFFFF")
        self.assertNotEqual(node.stroke, "none")

    def test_iconless_glyph_padding_and_fitting_survive_both_exports(self):
        page = small_page({"n": 1, "text": "step", "edges": ["request"]})
        page["nodes"][0].update(x=[180, 380], detail="Source details")
        sc = build.build_page(page, EmptyIcons())
        labels = [item for item in sc.of(Text) if item.owner == "source"]
        self.assertEqual(len(labels), 2)
        with tempfile.TemporaryDirectory() as tmp:
            svg_path, drawio_path = Path(tmp) / "test.svg", Path(tmp) / "test.drawio"
            svgout.write(sc, EmptyIcons(), svg_path)
            drawio.write([sc], EmptyIcons(), drawio_path)
            svg = ET.parse(svg_path)
            xml = ET.parse(drawio_path)
            for label in labels:
                with self.subTest(label=label.text):
                    self.assertEqual(label.x, 194)
                    self.assertEqual(label.width, 172)
                    element = svg.find(f".//*[@data-id='{label.id}']")
                    self.assertEqual(float(element.get("x")), 194)
                    self.assertEqual(float(element.get("data-w")), 172)
                    geometry = xml.find(f".//mxCell[@id='{label.id}']/mxGeometry")
                    self.assertEqual(float(geometry.get("x")), 14)
                    self.assertLessEqual(float(geometry.get("x")) + float(geometry.get("width")), 190)

    def test_drawio_keeps_edge_label_and_badge_on_their_edge(self):
        page = small_page({"n": 1, "text": "step", "edges": ["request"]})
        page["nodes"][1]["y"] = [330, 380]  # an elbow, so the anchor point is not trivially the midpoint
        page["edges"][0]["label"] = "HTTPS"
        sc = build.build_page(page, EmptyIcons())
        edge = next(item for item in sc.of(Edge) if item.id == "request")
        label = next(item for item in sc.of(Text) if item.id == edge.label_id)
        badge = next(item for item in sc.of(Badge) if item.role == "flow")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.drawio"
            drawio.write([sc], EmptyIcons(), path)
            cells = {c.get("id"): c for c in ET.parse(path).iter("mxCell")}

        def placed(cell):  # draw.io: point at relative x along the edge (-1 start, 1 end) plus the offset
            geometry = cell.find("mxGeometry")
            pts = edge.points
            along = (float(geometry.get("x")) + 1) / 2 * sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            for a, b in zip(pts, pts[1:]):
                if along <= math.dist(a, b) + 1e-6:
                    break
                along -= math.dist(a, b)
            t = along / math.dist(a, b)
            offset = geometry.find("mxPoint[@as='offset']")
            return (a[0] + t * (b[0] - a[0]) + float(offset.get("x")),
                    a[1] + t * (b[1] - a[1]) + float(offset.get("y")))

        width = label.width + 4
        left = {"start": label.x, "middle": label.x - width / 2, "end": label.x - width}[label.anchor]
        for cell, expected in ((cells[label.id], (left, label.y - label.size)),
                               (cells[badge.id], (badge.cx - badge.r, badge.cy - badge.r))):
            with self.subTest(cell=cell.get("id")):
                self.assertEqual(cell.get("parent"), "request")
                self.assertEqual(cell.find("mxGeometry").get("relative"), "1")
                for got, want in zip(placed(cell), expected):
                    self.assertAlmostEqual(got, want, delta=0.02)


if __name__ == "__main__":
    unittest.main()
