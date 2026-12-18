#!/usr/bin/env python3
"""Fetch, import, search and bundle the official Microsoft icon packs that render.py uses.

  python icon_tool.py packs                      # where each pack loads from
  python icon_tool.py fetch [--packs azure,fabric] [--force]
  python icon_tool.py import PACK PATH           # use an archive you downloaded yourself
  python icon_tool.py search "api management" [--pack azure]
  python icon_tool.py bundle --out FILE.zip [--packs azure,fabric]   # skill ZIP for hosts without network
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azdiagram.icons import BUNDLED_DIR, SKILL_DIR, IconLibrary, cache_dir, load_packs  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (azure-architecture-diagram skill)"}
# File types that a Microsoft 365 Copilot skill package may contain (checked 2026-12-18):
# https://learn.microsoft.com/plugins/build-copilot-chat-skills#add-supported-resources-and-scripts
ALLOWED = {".json", ".xml", ".yaml", ".yml", ".ini", ".config", ".utf8", ".docx", ".doc", ".docm", ".pdf",
           ".ppt", ".pptx", ".ppsm", ".xlsx", ".xls", ".xlsm", ".csv", ".tsv", ".txt", ".rtf", ".md",
           ".html", ".htm", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".log",
           ".py", ".js", ".mjs", ".cjs", ".ts", ".mts", ".sh", ".bash"}
SKILL_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class BundleError(ValueError):
    pass


def valid(path, pack):
    """True when `path` is an archive of the expected format that holds SVGs under the pack root."""
    root = pack.get("root", "")
    try:
        if pack["format"] == "zip":
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
        else:
            with tarfile.open(path, "r:gz") as t:
                names = t.getnames()
    except (OSError, zipfile.BadZipFile, tarfile.TarError):
        return False
    return any(n.startswith(root) and n.lower().endswith(".svg") for n in names)


def download(url, dest):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r, \
            open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def npm_pack(spec, dest):
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise RuntimeError("npm not found")
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([npm, "pack", spec, "--silent"], cwd=tmp, capture_output=True, text=True,
                           timeout=300)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout).strip()[:300])
        shutil.move(str(next(Path(tmp).glob("*.tgz"))), dest)


def fetch(names, force, cache, bundled=BUNDLED_DIR):
    packs, failed = load_packs(), []
    for name in names:
        p = packs[name]
        dest = cache / p["file"]
        if dest.exists() and not force and valid(dest, p):
            print(f"{name}: cached ({dest})")
            continue
        if not force and (bundled / f"{name}.json").exists():
            print(f"{name}: bundled with the skill ({bundled / f'{name}.json'}), no download needed")
            continue
        cache.mkdir(parents=True, exist_ok=True)
        part, errors = dest.with_name(dest.name + ".part"), []
        sources = ([("npm", p["npm"])] if p.get("npm") else []) + [("url", p["url"])]
        for how, src in sources:
            try:
                (npm_pack if how == "npm" else download)(src, part)
                if not valid(part, p):
                    raise RuntimeError("the download is not the expected icon archive")
                part.replace(dest)
                print(f"{name}: downloaded via {how} ({dest.stat().st_size // 1024} KB)")
                break
            except Exception as exc:  # report and try the next source
                errors.append(f"{how}: {exc}")
        else:
            failed.append(name)
            part.unlink(missing_ok=True)
            print(f"{name}: FAILED ({'; '.join(errors)})", file=sys.stderr)
    if failed:
        print(fetch_help(failed, packs), file=sys.stderr)
    return not failed


def fetch_help(failed, packs):
    """Every way forward in one message, so the user is asked once rather than once per pack."""
    hosts = sorted({urlparse(packs[n]["url"]).hostname for n in failed})
    return "\n".join([
        f"Icon packs not downloaded: {', '.join(failed)}. Choose one option "
        "(agents: give the user all options in one message):",
        f"  1. Allow HTTPS to {', '.join(hosts)}, then run the same fetch command again.",
        "  2. If skill scripts have no network access (for example in Microsoft 365 Copilot or Copilot "
        "Studio), build an offline bundle on a computer with network and upload it as the skill once: "
        f"icon_tool.py fetch --packs {','.join(failed)}, then icon_tool.py bundle --out FILE.zip. "
        "See references/icon-catalog.md, section '네트워크 없이 쓰기'.",
        "  3. Download these archives and run icon_tool.py import PACK FILE for each. An import lasts only "
        "as long as this environment's icon cache:",
        *[f"     {n}: {packs[n]['url']}" for n in failed]])


def skill_files(skill_dir):
    """Skill files to bundle, relative to the skill folder. Skips caches, dotfiles and the folders that
    a bundle adds (icons/, scripts/yaml/), so a bundle can also be rebuilt from an extracted bundle."""
    files = []
    for path in sorted(skill_dir.rglob("*")):
        parts = path.relative_to(skill_dir).parts
        if (path.is_file() and path.suffix != ".pyc"
                and not any(p.startswith(".") or p == "__pycache__" for p in parts)
                and parts[0] != "icons" and parts[:2] != ("scripts", "yaml")):
            files.append("/".join(parts))
    return files


def pyyaml_files():
    """The pure-Python PyYAML package and its MIT license as (ZIP name, bytes) pairs, plus the version.
    The Microsoft 365 Copilot skill runtime cannot install packages and does not list PyYAML."""
    from importlib import metadata

    import yaml

    package = Path(yaml.__file__).resolve().parent
    license_file = package / "LICENSE.txt"  # present when this runs from an extracted bundle
    if not license_file.exists():
        dist = metadata.distribution("PyYAML")
        found = [f for f in dist.files or [] if f.name.upper().startswith("LICENSE")]
        if not found:
            raise BundleError("the PyYAML license file was not found; reinstall PyYAML")
        license_file = Path(dist.locate_file(found[0]))
    files = [(f"scripts/yaml/{p.name}", p.read_bytes()) for p in sorted(package.glob("*.py"))]
    return files + [("scripts/yaml/LICENSE.txt", license_file.read_bytes())], yaml.__version__


def check_skill_md(text):
    """SKILL.md rules from the Microsoft 365 Copilot skill documentation."""
    import yaml

    parts = text.split("---", 2)
    meta = yaml.safe_load(parts[1]) if text.startswith("---") and len(parts) == 3 else None
    if not isinstance(meta, dict):
        return ["SKILL.md must start with YAML front matter between --- lines"]
    name, description = str(meta.get("name", "")), str(meta.get("description", ""))
    problems = []
    if len(name) > 64 or not SKILL_NAME.fullmatch(name):
        problems.append(f"name {name!r} must be 1-64 lowercase letters, digits and single hyphens")
    if not 1 <= len(description) <= 1024:
        problems.append(f"description must have 1-1,024 characters (has {len(description)})")
    if len(text) >= 20000:
        problems.append(f"SKILL.md must stay under 20,000 characters (has {len(text)})")
    return problems


def bundle(out, names, lib, skill_dir=SKILL_DIR):
    """Write a skill ZIP with SKILL.md at its root, the icon packs as icons/<pack>.json and PyYAML, using
    only file types that skill uploads accept. Returns a summary."""
    out, skill_dir = Path(out).resolve(), Path(skill_dir).resolve()
    if skill_dir in out.parents:
        raise BundleError(f"write the bundle outside the skill folder: {out}")
    entries = [(rel, (skill_dir / rel).read_bytes()) for rel in skill_files(skill_dir)]
    yaml_files, yaml_version = pyyaml_files()
    entries += yaml_files
    entries += [(f"icons/{n}.json", json.dumps(lib.export(n), ensure_ascii=False,
                                               separators=(",", ":")).encode("utf-8")) for n in names]
    problems = check_skill_md((skill_dir / "SKILL.md").read_text(encoding="utf-8"))
    problems += [f"{n} has a file type that skill uploads do not accept"
                 for n, _ in entries if Path(n).suffix.lower() not in ALLOWED]
    if problems:
        raise BundleError("; ".join(problems))
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    part.replace(out)
    largest = max(entries, key=lambda e: len(e[1]))
    return {"files": len(entries), "zip_bytes": out.stat().st_size,
            "raw_bytes": sum(len(d) for _, d in entries), "largest": (largest[0], len(largest[1])),
            "depth": max(n.count("/") for n, _ in entries), "pyyaml": yaml_version}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Manage the official icon packs.")
    ap.add_argument("--icons", help="icon cache directory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("packs")
    f = sub.add_parser("fetch")
    f.add_argument("--packs", help="comma-separated pack names (default: all)")
    f.add_argument("--force", action="store_true")
    i = sub.add_parser("import")
    i.add_argument("pack")
    i.add_argument("path")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--pack")
    s.add_argument("--limit", type=int, default=40)
    b = sub.add_parser("bundle", help="write a skill ZIP that includes the icons, for hosts without network")
    b.add_argument("--out", required=True, help="ZIP file to write, outside the skill folder")
    b.add_argument("--packs", help="comma-separated pack names (default: every cached or bundled pack)")
    a = ap.parse_args(argv)
    cache, packs = cache_dir(a.icons), load_packs()

    if a.cmd == "packs":
        lib = IconLibrary(a.icons)
        print(f"cache: {cache}")
        print(f"skill icons folder: {lib.bundled}")
        for name, p in packs.items():
            how = lib.source(name)
            f = cache / p["file"] if how == "cache" else lib.bundled / f"{name}.json"
            state = f"{how} {f.stat().st_size // 1024} KB" if how else "missing"
            print(f"  {name:14} {state:>16}  {p['title']}")
        return 0
    if a.cmd in ("fetch", "bundle"):
        names = a.packs.split(",") if a.packs else list(packs)
        unknown = [n for n in names if n not in packs]
        if unknown:
            print(f"unknown packs: {unknown}. Packs: {', '.join(packs)}", file=sys.stderr)
            return 2
    if a.cmd == "fetch":
        return 0 if fetch(names, a.force, cache) else 1
    if a.cmd == "bundle":
        lib = IconLibrary(a.icons)
        if not a.packs:
            names = [n for n in packs if lib.source(n)]
        missing = lib.missing(names) + ([] if a.packs or "azure" in names else ["azure"])
        if missing:
            print(f"icon packs not available for the bundle: {', '.join(missing)}. Run first: "
                  f"icon_tool.py fetch --packs {','.join(missing)}", file=sys.stderr)
            return 1
        try:
            r = bundle(a.out, names, lib)
        except BundleError as exc:
            print(f"bundle error: {exc}", file=sys.stderr)
            return 2
        mb = "{:.1f} MB".format
        print(f"wrote {Path(a.out).resolve()} ({mb(r['zip_bytes'] / 1e6)}): {r['files']} files, "
              f"{mb(r['raw_bytes'] / 1e6)} uncompressed, largest {r['largest'][0]} "
              f"({mb(r['largest'][1] / 1e6)}), folder depth {r['depth']}")
        print(f"icon packs: {', '.join(names)}; not included: "
              f"{', '.join(n for n in packs if n not in names) or 'none'}")
        print(f"PyYAML {r['pyyaml']} (MIT license) is included as scripts/yaml for hosts that lack it.")
        print("Upload the ZIP as the skill (SKILL.md is at its root): Microsoft 365 Copilot > Plugins > Add > "
              "Upload, or Copilot Studio > your agent > Build > Skills > Add skill > Upload a skill.")
        print("The ZIP contains Microsoft icons. Use it only for architecture diagrams, training or "
              "documentation, and do not publish it or commit it to a repository.")
        return 0
    if a.cmd == "import":
        if a.pack not in packs:
            print(f"unknown pack '{a.pack}'. Packs: {', '.join(packs)}", file=sys.stderr)
            return 2
        if not valid(a.path, packs[a.pack]):
            print(f"{a.path} is not the {a.pack} icon archive ({packs[a.pack]['format']} with SVGs under "
                  f"'{packs[a.pack].get('root', '')}')", file=sys.stderr)
            return 1
        cache.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(a.path, cache / packs[a.pack]["file"])
        print(f"{a.pack}: imported to {cache / packs[a.pack]['file']}")
        return 0
    hits = IconLibrary(a.icons).search(a.query, a.pack, a.limit)
    print("\n".join(hits) if hits else "no match (run 'icon_tool.py packs' to check the cache)")
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
