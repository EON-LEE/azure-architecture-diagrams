import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from PIL import Image, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "azure-architecture-diagram"
                        / "scripts"))

from azdiagram import png
import render


class EditablePngTests(unittest.TestCase):
    def test_embedded_source_keeps_all_pages_unicode_and_pixels(self):
        xml = '<mxfile><diagram id="one" name="한글 &amp; %"><mxGraphModel/></diagram><diagram id="two"/></mxfile>'
        with tempfile.TemporaryDirectory() as tmp:
            source, target, model = [Path(tmp) / n for n in ("image.png", "image.drawio.png", "image.drawio")]
            metadata = PngImagePlugin.PngInfo()
            metadata.add_text("Description", "Original metadata")
            Image.new("RGBA", (21, 19), (12, 30, 90, 128)).save(source, pnginfo=metadata)
            model.write_text(xml, encoding="utf-8")
            original = source.read_bytes()
            png.embed_drawio(source, target, model)
            self.assertEqual(source.read_bytes(), original)
            with Image.open(target) as actual, Image.open(source) as expected:
                self.assertEqual(actual.tobytes(), expected.tobytes())
                self.assertEqual(actual.size, expected.size)
                decoded = unquote(actual.info["mxfile"])
                self.assertEqual(decoded, xml)
                self.assertEqual(len(ET.fromstring(decoded).findall("diagram")), 2)
                self.assertEqual(actual.info["Description"], "Original metadata")

    def test_editable_png_without_png_is_rejected_before_reading_spec(self):
        with self.assertRaises(SystemExit) as raised:
            render.main(["missing.yaml", "--out", "unused", "--no-png", "--editable-png"])
        self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
