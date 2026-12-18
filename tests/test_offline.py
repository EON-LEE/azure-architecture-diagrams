import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "azure-architecture-diagram" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from azdiagram.icons import load_packs  # noqa: E402

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18"><rect width="18" height="18" fill="#0078d4"/></svg>'
MEMBER = "web/00046-icon-service-App-Services.svg"

# Runs a script while the named top-level modules may load only from the given folder (or nowhere),
# as on a skill host where they are not installed.
HIDE_INSTALLED = r'''
import importlib.machinery, runpy, sys
hidden, allowed = sys.argv[1].split(","), [p for p in sys.argv[2:3] if p]
class Hide:
    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] not in hidden:
            return None
        search = path or allowed
        spec = importlib.machinery.PathFinder.find_spec(name, search) if search else None
        if spec is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return spec
sys.meta_path.insert(0, Hide())
sys.argv = sys.argv[3:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def spec_yaml(source):
    return f"""\
title: Synthetic flow
canvas: {{width: 900, height: 640}}
nodes:
  - {source}
  - {{id: target, type: glyph, x: [420, 500], y: [250, 300], title: Target}}
edges:
  - {{id: request, from: source, to: target, label: Request}}
badges:
  - {{n: 1, edge: request}}
panel:
  box: [650, 0, 900, 640]
  steps: [{{n: 1, title: Request, text: Source calls target., edges: [request]}}]
  legend: none
"""


def run(args, env=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {}))
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=300)


NO_NETWORK = {k: "http://127.0.0.1:9" for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")}
NO_NETWORK.update(NO_PROXY="", no_proxy="")


class OfflineTests(unittest.TestCase):
    def test_bundle_renders_without_cache_network_or_installed_pyyaml(self):
        azure = load_packs()["azure"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "cache").mkdir()
            archive = tmp / "cache" / azure["file"]
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(azure["root"] + MEMBER, b"\xef\xbb\xbf" + SVG)

            r = run([SCRIPTS / "icon_tool.py", "--icons", tmp / "cache", "bundle", "--out", tmp / "skill.zip"])
            self.assertEqual(r.returncode, 0, r.stderr)
            with zipfile.ZipFile(tmp / "skill.zip") as z:
                names = z.namelist()
                z.extractall(tmp / "skill")
            self.assertIn("SKILL.md", names)
            self.assertIn("icons/azure.json", names)
            self.assertIn("scripts/yaml/LICENSE.txt", names)
            self.assertLessEqual({Path(n).suffix for n in names}, {".md", ".py", ".json", ".yaml", ".txt"})
            self.assertFalse([n for n in names if "__pycache__" in n])

            offline = dict(NO_NETWORK, AZDIAGRAM_ICON_CACHE=str(tmp / "empty"))
            r = run([tmp / "skill" / "scripts" / "icon_tool.py", "fetch", "--packs", "azure"], offline)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("bundled", r.stdout)

            spec = tmp / "spec.yaml"
            spec.write_text(spec_yaml('{id: source, at: [160, 275], icon: "azure:App-Services", title: App}'),
                            encoding="utf-8")
            r = run(["-c", HIDE_INSTALLED, "yaml,_yaml", tmp / "skill" / "scripts",
                     tmp / "skill" / "scripts" / "render.py", spec, "--out", tmp / "out", "--no-png"], offline)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            record, = json.loads((tmp / "out" / "icon-provenance.json").read_text(encoding="utf-8"))["icons"]
            self.assertEqual(record["archive_sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
            self.assertEqual(record["member"], azure["root"] + MEMBER)
            self.assertEqual(record["svg_sha256"], hashlib.sha256(SVG).hexdigest())

    def test_render_names_every_missing_pack_in_one_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.yaml"
            spec.write_text(spec_yaml('{id: source, at: [160, 275], icons: ["azure:App-Services", '
                                      '"fabric:Lakehouse"], title: App}'), encoding="utf-8")
            r = run([SCRIPTS / "render.py", spec, "--out", Path(tmp) / "out", "--icons", Path(tmp) / "empty",
                     "--no-png"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("fetch --packs azure,fabric", r.stderr)

    def test_failed_fetch_gives_every_option_in_one_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run([SCRIPTS / "icon_tool.py", "--icons", tmp, "fetch", "--packs", "azure,powerplatform"],
                    NO_NETWORK)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Icon packs not downloaded: azure, powerplatform.", r.stderr)
        self.assertEqual(r.stderr.count("icon_tool.py bundle"), 1)
        self.assertIn("arch-center.azureedge.net, download.microsoft.com", r.stderr)

    def test_missing_playwright_is_a_png_export_error_after_svg_and_drawio(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "flow.yaml"
            spec.write_text(spec_yaml("{id: source, type: glyph, x: [120, 200], y: [250, 300], title: Source}"),
                            encoding="utf-8")
            r = run(["-c", HIDE_INSTALLED, "playwright", "", SCRIPTS / "render.py", spec, "--out",
                     Path(tmp) / "out"])
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("PNG export error", r.stderr)
            self.assertIn("--no-png", r.stderr)
            self.assertTrue((Path(tmp) / "out" / "flow.svg").exists())
            self.assertTrue((Path(tmp) / "out" / "flow.drawio").exists())


if __name__ == "__main__":
    unittest.main()
