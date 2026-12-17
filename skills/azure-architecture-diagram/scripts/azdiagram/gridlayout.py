"""Opt-in grid layout: nodes take global [column, row] cells and groups wrap their members' cells.

Membership comes only from the authored `parent` ids. A group may also reserve empty cells with `cells`,
but a frame never encloses a node that is not its member, so the drawing cannot suggest a containment
(for example a PaaS service inside a subnet) that the spec does not state. The result is ordinary manual
geometry, so rendering and validation are shared."""
import copy
import math

from . import components as C, panel as P, refstyle as R, textfit
from .scene import Scene, Text

NODE_GEOMETRY = {"at", "x", "y", "col", "row"}
GROUP_GEOMETRY = {"pos", "box", "fit", "left", "right", "top", "bottom"}
MARGIN, HEADER_GAP, BAND_GAP, FOOTER_GAP = 40, 28, 40, 24


def _number(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or value < minimum:
        raise ValueError(f"{name} must be a finite number >= {minimum}")
    return float(value)


def _plain(value):
    return " · ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value or "")


def _spacing(page, th):
    """None for manual pages, else (column gap, row gap)."""
    layout = page.get("layout", "manual")
    layout = {"mode": layout} if isinstance(layout, str) else layout
    if not isinstance(layout, dict) or layout.get("mode") not in ("manual", "grid"):
        raise ValueError("layout must be 'manual', 'grid' or a mapping with mode: grid")
    extra = set(layout) - {"mode", "column_gap", "row_gap"}
    if extra:
        raise ValueError(f"layout: unknown keys {sorted(extra)} (allowed: column_gap, mode, row_gap)")
    if layout["mode"] == "manual":
        if len(layout) > 1:
            raise ValueError("layout: column_gap and row_gap need mode: grid")
        for kind, keys in (("nodes", ("pos",)), ("groups", ("pos", "cells"))):
            for item in page.get(kind) or []:
                for key in keys:
                    if isinstance(item, dict) and key in item:
                        raise ValueError(f"{kind[:-1]} {item.get('id')}: {key} needs layout: grid")
        if isinstance(page.get("panel"), dict) and "width" in page["panel"]:
            raise ValueError("panel.width needs layout: grid; manual pages set panel.box")
        return None
    return (_number(layout.get("column_gap", 96 * th["scale"]), "layout.column_gap", 16),
            _number(layout.get("row_gap", 64 * th["scale"]), "layout.row_gap", 16))


def _extent(node, th):
    """(outer, attach) boxes relative to the node anchor: the icon center for icon nodes, the box
    center for card, glyph and tile nodes."""
    kind = node.get("type", th["node_type"])
    if kind == "icon":
        if "w" in node or "h" in node:
            raise ValueError(f"grid node {node['id']}: icon nodes take icon_size and label_w, not w or h")
        core = R.core_box(th, node, 0, 0)
        lay = R.label_layout(th, node, core)
        # Fabric item icons are drawn a little larger than the core box (see refstyle.icon_node).
        grow = max(0, th["icon"].get("item_scale", 1) - 1) * node.get("icon_size", th["icon"]["size"]) / 2
        box = lay["outer"]
        outer = (min(box[0], core[0] - grow), min(box[1], core[1] - grow),
                 max(box[2], core[2] + grow), max(box[3], core[3] + grow))
        return outer, lay["attach"]
    if kind not in ("card", "glyph", "tile"):
        raise ValueError(f"node {node['id']}: unknown type '{kind}' (icon, card, glyph, tile)")
    style = th[kind]
    title = textfit.width(_plain(node.get("title")), node.get("title_size", style["title"]), True)
    detail = textfit.width(_plain(node.get("detail")), node.get("detail_size", style["detail"]))
    icon = node.get("icon_size", style["icon"]) if node.get("icon") else 0
    width = max(160 * th["scale"], max(title, detail) + (icon + 30 if icon and kind != "tile" else 28))
    height = style["h"]
    if kind == "glyph":  # an iconless glyph is a neutral box as tall as a service icon
        height = max(height, icon or th["icon"]["size"])
    if kind == "card" and node.get("chips"):
        width = max(width, max(textfit.width(str(c), 12.5) for c in node["chips"]) + 48)
        height += len(node["chips"]) * (style["chip_h"] + 8) + 8
    width = _number(node.get("w", width), f"node {node['id']} w", 1)
    height = _number(node.get("h", height), f"node {node['id']} h", 1)
    box = (-width / 2, -height / 2, width / 2, height / 2)
    return box, box


def _pad(group, gs):
    pad = group.get("pad", gs["pad"])
    if isinstance(pad, (int, float)) and not isinstance(pad, bool):
        pad = [pad] * 4
    if not isinstance(pad, (list, tuple)) or len(pad) != 4:
        raise ValueError(f"group {group['id']}: pad needs one number or four numbers")
    pad = [_number(v, f"group {group['id']} pad") for v in pad]
    pad[1] = max(pad[1], gs["tile"] + 16, gs["label"] + 28)  # the title row sits in the top padding
    return pad


def _heading(group, th):
    """Width a group needs so its title (and sublabel) fit without shrinking (see refstyle.group and
    components.group for the title positions)."""
    gs, ref = th["group"], th["style"] == "reference"
    bold = gs["label_bold"] if ref else True
    label = textfit.width(_plain(group.get("label")), gs["label"], bold) if group.get("label") else 0
    sub = textfit.width(_plain(group.get("sublabel")), gs["sublabel"]) if group.get("sublabel") else 0
    if not ref:  # icon and label on the left, sublabel against the right edge
        lead = 16 + gs["icon"] if group.get("icon") else 12
        return max(lead + label + 12 + (sub + 16 if sub else 0), sub / 0.55)
    kind = th["group_kinds"].get(group.get("kind", "plain")) or {}
    if group.get("label_align", kind.get("label_align", "left")) == "center":
        return label + 24
    lead = gs["tile"] + 12 if group.get("icon") else 12
    return lead + label + 10 + (10 + max(sub, 41) if sub else 0)


def _index(page):
    groups, nodes = {}, {}
    for table, kind in ((groups, "groups"), (nodes, "nodes")):
        for item in page.get(kind) or []:
            if not isinstance(item, dict) or not item.get("id"):
                raise ValueError(f"{kind[:-1]} without id: {item}")
            if item["id"] in groups or item["id"] in nodes:
                raise ValueError(f"duplicate ids: ['{item['id']}']")
            table[item["id"]] = item
    if not nodes:
        raise ValueError("layout: grid needs at least one node with pos")
    return groups, nodes


def resolve(page, th):
    """Turn a grid page into manual geometry; manual pages are returned unchanged."""
    spacing = _spacing(page, th)
    if spacing is None:
        return page
    gap_x, gap_y = spacing
    page = copy.deepcopy(page)
    groups, nodes = _index(page)

    def chain(name):
        out, parent = [], (groups.get(name) or nodes[name]).get("parent")
        while parent is not None:
            if parent not in groups:
                raise ValueError(f"grid {name}: unknown parent group '{parent}'")
            if parent == name or parent in out:
                raise ValueError(f"grid parent cycle: {' -> '.join([name, *out, parent])}")
            out.append(parent)
            parent = groups[parent].get("parent")
        return out

    up = {name: chain(name) for name in [*groups, *nodes]}
    cells = {}
    for name, node in nodes.items():
        manual = sorted(NODE_GEOMETRY & set(node))
        if manual:
            raise ValueError(f"grid node {name}: remove manual geometry {manual}; pos sets its cell")
        pos = node.get("pos")
        if not isinstance(pos, (list, tuple)) or len(pos) != 2 or any(type(v) is not int or v < 0 for v in pos):
            raise ValueError(f"grid node {name}: pos must be [column, row] with non-negative integers")
        cell = (pos[0], pos[1])
        if cell in cells:
            raise ValueError(f"duplicate pos {list(cell)}: nodes {cells[cell]} and {name} share a cell")
        cells[cell] = name
    for gid, group in groups.items():
        manual = sorted(GROUP_GEOMETRY & set(group))
        if manual:
            raise ValueError(f"grid group {gid}: remove {manual}; a grid group wraps the cells of its member nodes "
                             "(and its optional cells corners)")

    span, used = {}, ({c for c, _ in cells}, {r for _, r in cells})

    def extent(gid):
        """Cells of the member nodes, the optional `cells` corners and the child groups."""
        if gid not in span:
            mine = [cell for cell, name in cells.items() if gid in up[name]]
            if not mine:
                raise ValueError(f"grid group {gid} is empty; it needs at least one member node")
            extra = groups[gid].pop("cells", None)
            if extra is not None:
                if not isinstance(extra, (list, tuple)) or len(extra) != 2 or any(
                        not isinstance(p, (list, tuple)) or len(p) != 2 or any(type(v) is not int or v < 0 for v in p)
                        for p in extra):
                    raise ValueError(f"grid group {gid}: cells must be two [column, row] corners with "
                                     "non-negative integers")
                for c, r in extra:
                    if c not in used[0] or r not in used[1]:
                        raise ValueError(f"grid group {gid}: cells corner {[c, r]} must be on a column and a row "
                                         "that hold nodes")
                mine += [tuple(p) for p in extra]
            for child in (h for h in groups if groups[h].get("parent") == gid):
                c0, r0, c1, r1 = extent(child)
                mine += [(c0, r0), (c1, r1)]
            span[gid] = (min(c for c, _ in mine), min(r for _, r in mine),
                         max(c for c, _ in mine), max(r for _, r in mine))
        return span[gid]

    for gid in groups:
        extent(gid)
    for gid, (c0, r0, c1, r1) in span.items():
        for (c, r), name in cells.items():
            if c0 <= c <= c1 and r0 <= r <= r1 and gid not in up[name]:
                raise ValueError(f"grid node {name} at {[c, r]} lies inside the cells of group {gid} (columns "
                                 f"{c0}-{c1}, rows {r0}-{r1}) but is not its member; move the node or set parent")
    ids = list(groups)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            A, B = span[a], span[b]
            if a not in up[b] and b not in up[a] and A[0] <= B[2] and B[0] <= A[2] and A[1] <= B[3] \
                    and B[1] <= A[3]:
                raise ValueError(f"grid groups {a} and {b} overlap; nest one with parent or give each its own "
                                 "columns or rows")

    # Nested frames that start or end on the same track stack their padding.
    pads = {gid: _pad(group, th["group"]) for gid, group in groups.items()}
    inset = {}

    def inner(gid):
        if gid not in inset:
            out = list(pads[gid])
            for child in (h for h in groups if groups[h].get("parent") == gid):
                sub = inner(child)
                for side in range(4):
                    if span[child][side] == span[gid][side]:
                        out[side] = max(out[side], pads[gid][side] + sub[side])
            inset[gid] = out
        return inset[gid]

    need = [{}, {}, {}, {}]  # left, top, right, bottom room per column or row index
    for gid in groups:
        for side in range(4):
            key = span[gid][side]
            need[side][key] = max(need[side].get(key, 0), inner(gid)[side])

    extents = {name: _extent(node, th) for name, node in nodes.items()}
    cols, rows = sorted({c for c, _ in cells}), sorted({r for _, r in cells})
    lo_x, hi_x = dict.fromkeys(cols, 0.0), dict.fromkeys(cols, 0.0)
    lo_y, hi_y = dict.fromkeys(rows, 0.0), dict.fromkeys(rows, 0.0)
    for (c, r), name in cells.items():
        x1, y1, x2, y2 = extents[name][0]
        lo_x[c], hi_x[c] = max(lo_x[c], -x1), max(hi_x[c], x2)
        lo_y[r], hi_y[r] = max(lo_y[r], -y1), max(hi_y[r], y2)
    gap_c = {c: need[2].get(c, 0) + need[0].get(n, 0) + gap_x for c, n in zip(cols, cols[1:])}
    gap_r = {r: need[3].get(r, 0) + need[1].get(n, 0) + gap_y for r, n in zip(rows, rows[1:])}

    # Label-aware spacing: a labelled straight edge between neighbouring cells gets room for its label
    # (on the line for a horizontal edge, beside it for a vertical one).
    size, bold, k = th["edge"]["label"], th["edge"]["label_bold"], th["scale"]
    for edge in page.get("edges") or []:
        if not isinstance(edge, dict) or not edge.get("label") or \
                {"x", "y", "via", "points", "label_at"} & set(edge):
            continue
        ends = [nodes.get(edge.get("from")), nodes.get(edge.get("to"))]
        if None in ends:
            continue
        (c1, r1), (c2, r2) = ends[0]["pos"], ends[1]["pos"]
        if r1 == r2 and c1 != c2:
            axis, keys, gaps, lo, hi = 0, cols, gap_c, lo_x, hi_x
            room = textfit.width(_plain(edge["label"]), size, bold)
        elif c1 == c2 and r1 != r2:
            axis, keys, gaps, lo, hi = 1, rows, gap_r, lo_y, hi_y
            room = size * 1.5
        else:
            continue
        first, second = sorted(ends, key=lambda n: n["pos"][axis])
        a, b = first["pos"][axis], second["pos"][axis]
        if keys.index(b) != keys.index(a) + 1:
            continue
        if set(up[first["id"]]) != set(up[second["id"]]):  # the label must fit between the frames
            free = gaps[a] - need[2 + axis].get(a, 0) - need[axis].get(b, 0)
            gaps[a] += max(0.0, room + 32 * k - free)
        else:  # between the two attach boxes
            run = (hi[a] - extents[first["id"]][1][2 + axis]) + gaps[a] + (lo[b] + extents[second["id"]][1][axis])
            gaps[a] += max(0.0, room + (64 if axis == 0 else 32) * k - run)

    def span_width(gid):
        c0, _, c1, _ = span[gid]
        inside = cols[cols.index(c0):cols.index(c1) + 1]
        return (sum(lo_x[c] + hi_x[c] for c in inside) + sum(gap_c[c] for c in inside[:-1])
                + inner(gid)[0] + inner(gid)[2])

    for gid in sorted(groups, key=lambda g: len(up[g]), reverse=True):
        short = _heading(groups[gid], th) - span_width(gid)
        if short > 0:
            c0, _, c1, _ = span[gid]
            inside = cols[cols.index(c0):cols.index(c1) + 1]
            for c in inside:
                lo_x[c] += short / len(inside) / 2
                hi_x[c] += short / len(inside) / 2

    def centers(keys, lo, hi, gaps, start):
        out, at = {}, start
        for i, key in enumerate(keys):
            at += lo[key]
            out[key] = at
            at += hi[key] + (gaps[key] if i + 1 < len(keys) else 0)
        return out, at

    xs, x_end = centers(cols, lo_x, hi_x, gap_c, MARGIN + need[0].get(cols[0], 0))
    content_w = x_end + need[2].get(cols[-1], 0) - MARGIN

    bands, panel, canvas = page.get("bands") or [], page.get("panel"), page.get("canvas") or {}
    for item in [*bands, *([panel] if panel else [])]:
        if "box" in item:
            raise ValueError("layout: grid sizes the panel and bands; remove their box")
    panel_w = None
    if panel and "width" in panel:
        panel_w = _number(panel.pop("width"), "panel.width", 240)
    elif panel and "width" in canvas:
        panel_w = 460 * k
    area_w = max(content_w, 640 * k, *(len(b.get("items") or []) * 240 * k + 28 for b in bands))
    if "width" in canvas:
        area_w = max(area_w, _number(canvas["width"], "canvas.width", 1) - 2 * MARGIN - (panel_w if panel else 0))
    shift = (area_w - content_w) / 2
    right = MARGIN + area_w

    measure = Scene("measure", "", right + MARGIN, 10000, th)
    if th["style"] == "reference":
        top = R.header(measure, th, page, right) + HEADER_GAP
    else:
        C.header(measure, th, page)
        top = max((t.y + t.size * 0.3 for t in measure.of(Text)), default=0) + 2 * HEADER_GAP
    ys, y_end = centers(rows, lo_y, hi_y, gap_r, top + need[1].get(rows[0], 0))
    bottom = y_end + need[3].get(rows[-1], 0)
    for band in bands:
        height = P.band_height(th, band, area_w)
        band["box"] = [MARGIN, round(bottom + BAND_GAP, 2), round(right, 2), round(bottom + BAND_GAP + height, 2)]
        bottom = band["box"][3]
    first = len(measure.items)
    if th["style"] == "reference":
        R.footer(measure, th, page, right)
    else:
        C.footer(measure, th, page)
    tops = [t.y - t.size for t in measure.items[first:] if isinstance(t, Text)]
    height = bottom + FOOTER_GAP + (measure.height - min(tops) if tops else 16)
    if panel:
        used = list(dict.fromkeys(e.get("kind", "request") for e in page.get("edges") or [] if isinstance(e, dict)))
        if panel_w is None:  # the narrowest panel that is no taller than the diagram
            widths = [w * k for w in range(460, 641, 20)]
            panel_w = next((w for w in widths if P.sidebar_height(th, panel, w, used) <= height), widths[-1])
        height = max(height, P.sidebar_height(th, panel, panel_w, used))
    if "height" in canvas:
        height = max(height, _number(canvas["height"], "canvas.height", 1))
    W, H = math.ceil(right + MARGIN + (panel_w if panel else 0)), math.ceil(height)

    for (c, r), name in cells.items():
        node = nodes[name]
        node.pop("pos")
        cx, cy = xs[c] + shift, ys[r]
        if node.get("type", th["node_type"]) == "icon":
            node["at"] = [round(cx, 2), round(cy, 2)]
        else:
            x1, y1, x2, y2 = extents[name][0]
            node["x"], node["y"] = [round(cx + x1, 2), round(cx + x2, 2)], [round(cy + y1, 2), round(cy + y2, 2)]
    for gid, group in groups.items():
        c0, r0, c1, r1 = span[gid]
        left, top_room, right_room, bottom_room = inner(gid)
        group["box"] = [round(xs[c0] - lo_x[c0] - left + shift, 2), round(ys[r0] - lo_y[r0] - top_room, 2),
                        round(xs[c1] + hi_x[c1] + right_room + shift, 2), round(ys[r1] + hi_y[r1] + bottom_room, 2)]
    if panel:
        panel["box"] = [round(right + MARGIN, 2), 0, W, H]
    page["canvas"] = {"width": W, "height": H}
    return page
