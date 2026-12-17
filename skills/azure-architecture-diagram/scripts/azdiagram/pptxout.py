"""Editable PowerPoint export of the shared scene, with SVG icons and PNG fallbacks."""
import base64
import tempfile
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import Part
from pptx.util import Inches, Pt

from .scene import Badge, Edge, Image, Rect, Swatch, Text
from .svgout import pieces

SVG_NS = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"


def _color(value):
    return RGBColor.from_string(value.lstrip("#"))


def _line(shape, color, width, dash, scale):
    shape._element.spPr.append(OxmlElement("a:effectLst"))
    if color == "none":
        shape.line.fill.background()
        return
    shape.line.color.rgb = _color(color)
    shape.line.width = round(width * scale)
    if dash:
        pattern = [float(v) for v in dash.split()]
        if width <= 0 or any(v <= 0 for v in pattern):
            raise ValueError("PPTX dashed lines require positive width and dash lengths")
        if len(pattern) % 2:
            pattern *= 2
        custom = OxmlElement("a:custDash")
        for d, s in zip(pattern[::2], pattern[1::2]):
            stop = OxmlElement("a:ds")
            stop.set("d", str(max(1, round(d / width * 100000))))
            stop.set("sp", str(max(1, round(s / width * 100000))))
            custom.append(stop)
        shape.line._get_or_add_ln().append(custom)


def _fill(shape, color):
    if color == "none":
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _color(color)


def _arrow(shape, end, head):
    arrow = OxmlElement("a:tailEnd" if end else "a:headEnd")
    arrow.set("type", "arrow" if head == "open" else "triangle")
    arrow.set("w", "med")
    arrow.set("len", "med")
    shape.line._get_or_add_ln().append(arrow)


def _connector(slide, points, color, width, dash, scale, offset, name, arrow=False, head="filled"):
    coords = [(round(x * scale + offset[0]), round(y * scale + offset[1])) for x, y in points]
    builder = slide.shapes.build_freeform(*coords[0])
    builder.add_line_segments(coords[1:], close=False)
    shape = builder.convert_to_shape()
    shape.name = name
    _fill(shape, "none")
    _line(shape, color, width, dash, scale)
    if arrow:
        _arrow(shape, True, head)
    return shape


def _text(shape, item, font, scale):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = False
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    paragraph = frame.paragraphs[0]
    paragraph.alignment = {"start": PP_ALIGN.LEFT, "middle": PP_ALIGN.CENTER, "end": PP_ALIGN.RIGHT}[item.anchor]
    paragraph.space_before = paragraph.space_after = Pt(0)
    paragraph.line_spacing = 1.0
    for value, bold in item.runs or [(item.text, item.bold)]:
        run = paragraph.add_run()
        run.text = value
        run.font.name = font
        run.font.size = round(item.size * scale)
        run.font.bold = bold
        run.font.color.rgb = _color(item.color)
    if item.halo:
        _fill(shape, item.halo if isinstance(item.halo, str) else "#FFFFFF")


def write(scenes, lib, path):
    """One slide per scene; all slides share a size and smaller scenes are centered."""
    from . import png

    if not scenes:
        raise ValueError("PPTX export requires at least one scene")
    max_w, max_h = max(sc.width for sc in scenes), max(sc.height for sc in scenes)
    scale = Inches(13.333333) / max_w
    presentation = Presentation()
    presentation.slide_width = round(max_w * scale)
    presentation.slide_height = round(max_h * scale)
    presentation.core_properties.title = scenes[0].title or scenes[0].name
    presentation.core_properties.subject = "Azure architecture diagram"
    presentation.core_properties.author = "azure-architecture-diagram"
    keys = sorted({item.key for sc in scenes for item in sc.of(Image)})
    with tempfile.TemporaryDirectory(prefix="azdiagram-pptx-") as tmp:
        tmp = Path(tmp)
        icons, jobs = {}, []
        for index, key in enumerate(keys):
            svg = lib.get(key)
            src, fallback = tmp / f"icon-{index}.svg", tmp / f"icon-{index}.png"
            encoded = base64.b64encode(svg).decode("ascii")
            src.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">'
                '<image width="256" height="256" preserveAspectRatio="xMidYMid meet" '
                f'href="data:image/svg+xml;base64,{encoded}"/></svg>', encoding="utf-8")
            jobs.append((src, fallback, 256, 256))
            icons[key] = (svg, fallback)
        if jobs:
            png.render(jobs, 1, transparent=True)
        for sc in scenes:
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            offset = ((max_w - sc.width) * scale / 2, (max_h - sc.height) * scale / 2)
            font = sc.theme["drawio_font"]

            def position(x, y, w, h):
                return (round(x * scale + offset[0]), round(y * scale + offset[1]),
                        max(1, round(w * scale)), max(1, round(h * scale)))

            for item in sc.items:
                if isinstance(item, Rect):
                    shape = slide.shapes.add_shape(
                        MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE if item.radius else MSO_AUTO_SHAPE_TYPE.RECTANGLE,
                        *position(item.x, item.y, item.w, item.h))
                    if item.radius:
                        shape.adjustments[0] = min(0.5, item.radius / min(item.w, item.h))
                    _fill(shape, item.fill)
                    _line(shape, item.stroke, item.sw, item.dash, scale)
                elif isinstance(item, Text):
                    w = item.width + 4
                    x = item.x - w if item.anchor == "end" else item.x - w / 2 if item.anchor == "middle" else item.x
                    shape = slide.shapes.add_textbox(*position(x, item.y - item.size, w, item.size * 1.5))
                    _text(shape, item, font, scale)
                elif isinstance(item, Image):
                    svg, fallback = icons[item.key]
                    shape = slide.shapes.add_picture(str(fallback), *position(item.x, item.y, item.size, item.size))
                    package = presentation.part.package
                    image_part = Part(package.next_partname("/ppt/media/vector%d.svg"),
                                      "image/svg+xml", package, svg)
                    relation = slide.part.relate_to(image_part, RT.IMAGE)
                    extension = OxmlElement("a:ext")
                    extension.set("uri", SVG_EXT)
                    svg_blip = etree.Element(f"{{{SVG_NS}}}svgBlip", nsmap={"asvg": SVG_NS})
                    svg_blip.set("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed", relation)
                    extension.append(svg_blip)
                    extensions = OxmlElement("a:extLst")
                    extensions.append(extension)
                    shape._element.blipFill.blip.append(extensions)
                    shape._element.nvPicPr.cNvPr.set("descr", f"Official icon: {item.key}")
                elif isinstance(item, Edge):
                    if item.arrow != "end":
                        raise ValueError(f"PPTX edge {item.id}: arrow must point from source to target")
                    segments = pieces(item.points, item.gaps, sc.theme["edge"]["gap"])
                    for i, points in enumerate(segments):
                        _connector(slide, points, item.color, item.width, item.dash, scale, offset,
                                   f"{item.id}:{i}", i == len(segments) - 1, sc.theme["edge"]["head"])
                    continue
                elif isinstance(item, Badge):
                    shape = slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.OVAL,
                                                   *position(item.cx - item.r, item.cy - item.r, item.r * 2, item.r * 2))
                    _fill(shape, item.color)
                    _line(shape, item.ring, 2, None, scale)
                    _text(shape, Text(item.id, 0, 0, item.n, item.size, "#FFFFFF", True, "middle"), font, scale)
                    shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
                elif isinstance(item, Swatch):
                    _connector(slide, [(item.x1, item.y), (item.x2, item.y)], item.color, item.width,
                               item.dash, scale, offset, item.id)
                    continue
                else:
                    raise TypeError(f"PPTX cannot export primitive {type(item).__name__}")
                shape.name = item.id
            slide.notes_slide.notes_text_frame.text = (
                f"{sc.title or sc.name}\n{sc.desc}\n"
                "Structural and drawing checks do not prove Azure architecture correctness. "
                "Review Learn sources, service/network placement, permissions and operating assumptions.\n"
                "Text, boundaries, badges and routed connectors are editable. Icons are embedded SVG "
                "pictures with PNG fallbacks, not individually editable SVG paths. Connectors preserve "
                "the authored route and are not automatically reattached when nodes move."
            )
        presentation.save(path)
