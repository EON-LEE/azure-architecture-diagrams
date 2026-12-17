import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "azure-architecture-diagram"
                        / "scripts"))

from azdiagram import build, textfit, validate  # noqa: E402
from azdiagram.gridlayout import resolve  # noqa: E402
from azdiagram.scene import Edge  # noqa: E402
from azdiagram.style import make_theme  # noqa: E402


class FakeIcons:
    """Accepts any icon key; layout and validation do not need the icon files."""

    def get(self, key, owner=None, stand_in=False):
        return None

    def is_item(self, key):
        return False


def grid_page():
    return {
        "id": "main",
        "title": "Synthetic grid layout",
        "layout": "grid",
        "groups": [
            {"id": "outer", "label": "Azure subscription", "kind": "azure"},
            {"id": "inner", "label": "Virtual network", "kind": "vnet", "parent": "outer"},
        ],
        "nodes": [
            {"id": "client", "type": "glyph", "title": "External client", "pos": [0, 0]},
            {"id": "one", "icon": "web", "title": "Web app", "parent": "inner", "pos": [1, 0]},
            {"id": "two", "icon": "api", "title": "Application programming interface gateway",
             "detail": "Regional entry point", "parent": "inner", "pos": [2, 0]},
            {"id": "three", "icon": "vault", "title": "Key vault", "parent": "outer", "pos": [1, 1]},
            {"id": "four", "icon": "storage", "title": "Storage account", "parent": "outer", "pos": [2, 1]},
        ],
        "edges": [
            {"id": "call", "from": "client", "to": "one", "label": "HTTPS"},
            {"id": "forward", "from": "one", "to": "two", "label": "Internal API"},
            {"id": "secret", "from": "one", "to": "three", "label": "Secrets", "kind": "control"},
        ],
        "badges": [{"n": 1, "edge": "call"}, {"n": 2, "edge": "forward"}],
        "panel": {"title": "Workflow", "steps": [
            {"n": 1, "text": "The client calls the web app.", "edges": ["call"]},
            {"n": 2, "text": "The web app forwards the request.", "edges": ["forward"]},
        ]},
        "footer": {"left": ["Synthetic test fixture"]},
    }


def center(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


class GridLayoutTests(unittest.TestCase):
    def test_grid_resolves_global_cells_without_changing_the_spec(self):
        page = grid_page()
        before = copy.deepcopy(page)
        resolved = resolve(page, make_theme())
        self.assertEqual(page, before)
        self.assertFalse(any("pos" in n for n in resolved["nodes"]))
        self.assertEqual({n["id"]: n.get("parent") for n in resolved["nodes"]},
                         {n["id"]: n.get("parent") for n in before["nodes"]})

        sc = build.build_page(page, FakeIcons())
        box = sc.boxes
        self.assertLess(box["client"][2], box["outer"][0])
        self.assertLess(box["inner"][3], box["three"][1])
        self.assertLess(box["inner"][2], box["outer"][2])
        self.assertLess(sc.width, 1920)
        self.assertLess(sc.height, 1080)
        row = center(box["client"])[1]
        for name in ("one", "two"):
            self.assertAlmostEqual(center(sc.core[name])[1], row, places=1)
        self.assertAlmostEqual(center(sc.core["one"])[0], center(sc.core["three"])[0], places=1)

        findings = validate.validate(sc)
        self.assertEqual([f for f in findings if f["level"] != "info"], [])

    def test_labelled_neighbours_get_room_for_their_label(self):
        page = grid_page()
        page["edges"][1]["label"] = "A deliberately long request label"
        sc = build.build_page(page, FakeIcons())
        edge = next(e for e in sc.of(Edge) if e.id == "forward")
        self.assertTrue(edge.label_id)
        gap = sc.core["two"][0] - sc.core["one"][2]
        self.assertGreaterEqual(gap, textfit.width(page["edges"][1]["label"], 13) + 64)
        findings = validate.validate(sc)
        self.assertEqual([f for f in findings if f["level"] == "error"], [])
        self.assertNotIn("text-on-border", {f["code"] for f in findings})

    def test_manual_pages_are_returned_unchanged(self):
        page = {"id": "main", "nodes": [{"id": "a", "at": [100, 100]}]}
        self.assertIs(resolve(page, make_theme()), page)

    def test_group_cells_reserve_empty_cells_without_capturing_nodes(self):
        page = {"id": "main", "title": "Reserved cells", "layout": "grid",
                "groups": [{"id": "wide", "label": "Integration subnet", "cells": [[0, 0], [2, 0]]}],
                "nodes": [{"id": "a", "type": "glyph", "title": "A", "pos": [0, 1]},
                          {"id": "b", "type": "glyph", "title": "B", "parent": "wide", "pos": [1, 0]},
                          {"id": "c", "type": "glyph", "title": "C", "pos": [2, 1]}]}
        resolved = resolve(page, make_theme())
        box = {g["id"]: g["box"] for g in resolved["groups"]}["wide"]
        node = {n["id"]: (n["x"], n["y"]) for n in resolved["nodes"]}
        self.assertNotIn("cells", resolved["groups"][0])
        self.assertLessEqual(box[0], node["a"][0][0])
        self.assertGreaterEqual(box[2], node["c"][0][1])
        self.assertLess(box[3], node["a"][1][0])

    def test_layout_options_are_validated(self):
        theme = make_theme()
        cases = [
            ({"layout": "auto"}, "layout must be"),
            ({"layout": {"mode": "grid", "gap": 10}}, "unknown keys"),
            ({"layout": {"mode": "grid", "column_gap": 4}}, "column_gap"),
            ({"layout": {"mode": "manual", "row_gap": 40}}, "need mode: grid"),
            ({"layout": "manual"}, "pos needs layout: grid"),
            ({"panel": {"width": 500, "steps": []}, "layout": "manual"}, "panel.width needs layout: grid"),
            ({"groups": [{"id": "g", "cells": [[0, 0], [1, 0]]}], "layout": "manual"},
             "cells needs layout: grid"),
        ]
        for change, message in cases:
            with self.subTest(change=change):
                page = grid_page()
                page.update(change)
                if change.get("panel") or change.get("groups"):
                    for node in page["nodes"]:
                        node.pop("pos")
                        node.pop("parent", None)
                with self.assertRaisesRegex(ValueError, message):
                    resolve(page, theme)

    def test_invalid_grid_specs_fail_with_a_clear_message(self):
        def edit(fn):
            page = grid_page()
            fn(page)
            return page

        def node(page, name):
            return next(n for n in page["nodes"] if n["id"] == name)

        cases = {
            "duplicate pos": lambda p: node(p, "three").update(pos=[1, 0]),
            "unknown parent group": lambda p: node(p, "three").update(parent="missing"),
            "grid parent cycle": lambda p: p["groups"][0].update(parent="inner"),
            "non-negative integers": lambda p: node(p, "three").update(pos=[True, 0]),
            "manual geometry": lambda p: node(p, "three").update(x=[0, 10]),
            "is empty": lambda p: p["groups"].append({"id": "empty", "label": "No members"}),
            "but is not its member": lambda p: node(p, "four").pop("parent"),
            "wraps the cells": lambda p: p["groups"][1].update(box=[0, 0, 10, 10]),
            # a1/a2 and b1/b2 frame crossing rectangles that meet only in the empty cell [1, 1]
            "overlap": lambda p: p.update(
                groups=[{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
                nodes=[{"id": name, "type": "glyph", "title": name, "parent": name[0], "pos": pos}
                       for name, pos in (("a1", [0, 1]), ("a2", [1, 0]), ("b1", [1, 2]), ("b2", [2, 1]))]),
            "remove their box": lambda p: p["panel"].update(box=[0, 0, 10, 10]),
            "two \\[column, row\\] corners": lambda p: p["groups"][1].update(cells=[1, 0]),
            "must be on a column and a row that hold nodes": lambda p: p["groups"][1].update(cells=[[1, 0], [7, 0]]),
            "three at \\[1, 1\\] lies inside the cells of group inner": lambda p: p["groups"][1].update(
                cells=[[1, 0], [2, 1]]),
        }
        for message, change in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    resolve(edit(change), make_theme())


if __name__ == "__main__":
    unittest.main()
