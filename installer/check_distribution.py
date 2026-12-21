"""Manual check of what may leave this PC: the installer's Excludes rules and the built site.

Run from the project root: python installer/check_distribution.py
It reads the rules in ShortsStudio.iss and tries them on sample paths. It does not compile or open an installer,
so a pass here does not replace looking at the files of a real build.
"""
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISS = ROOT / "installer/ShortsStudio.iss"
DISTS = ("site/dist", "site/cloudflare/dist")

BLOCKED = r"""
studio\my_channels.py
tests\check.py
tests\test_routes.py
tools\make_icon.py
site\index.html
site\cloudflare\dist\index.html
commerce\server.py
commerce\sign_pack.py
local-engine.ssengine
private\local-engine.zip
.channels-abcd.tmp
.engine-install.json
.studio.lock
.engine-install-abcd.tmp
.ss-install-abc\old\0
commerce\private\packs\engine.zip
.wrangler\state\db.sqlite
viral_engines\pack.zip
node_modules\pkg\index.js
examples\node_modules\pkg\index.js
.dev.vars
ui\.dev.vars.production
.env
ui\.env.local
ui\prod.env
ui\sign.pem
ui\sign.key
ui\sign.pfx
ui\sign.p12
""".split()
SHIPPED = r"""
app.py
studio\channels.py
studio\engine_install.py
studio\engine_recovery.py
studio\engine_pack.py
studio\gallery_packs.py
ui\index.html
ui\gallery.js
ui\market.js
ui\gallery\in_this_town.jpg
ui\lang\en.js
skills\catalog.json
installer\deps.ps1
examples\starter\engine\_engine\make.py
examples\looks\lowpoly\style.js
""".split()

BAD_DIRS = {"commerce", "viral_engines", "node_modules", ".wrangler"}
BAD_FILES = ("*.zip", "*.ssengine", "*.pem", "*.key", "*.pfx", "*.p12", ".env*", "*.env", ".dev.vars*",
             "*.db", "*.sqlite", "*.sqlite-*", "keys.json", "channels.json", "prefs.json", "remote.json",
             "youtube.json", "instagram.json")
MEDIA = {".mp4", ".png", ".jpg", ".webp", ".woff2", ".ico"}
BAD_TEXT = ((re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY"), "private key inside"),
            (re.compile(rb"(?<![a-z0-9])commerce[\\/]", re.I), "mentions a commerce path"))


def excluded(path, rules):
    """Inno Setup matching: a rule fits the end of the path, or its start with a leading backslash. An excluded folder is not entered."""
    parts = path.lower().split("\\")
    for end in range(1, len(parts) + 1):
        for rule in rules:
            pattern = rule.lower().removeprefix("\\")
            size = pattern.count("\\") + 1
            if size > end:
                continue
            piece = parts[:size] if rule.startswith("\\") else parts[end - size:end]
            if fnmatchcase("\\".join(piece), pattern):
                return True
    return False


def check_installer():
    raw = ISS.read_bytes()
    problems = [] if raw.startswith(b"\xef\xbb\xbf") else ["ShortsStudio.iss has no UTF-8 BOM, the accents may break"]
    text = re.sub(r"\\[ \t]*\r?\n[ \t]*", "", raw.decode("utf-8-sig"))  # join the lines that end in a backslash
    lines = re.findall(r"^[ \t]*Source:.*$", text, re.M | re.I)
    if len(lines) != 1 or not re.match(r'\s*Source:\s*"\.\.\\\*"', lines[0], re.I):
        return problems + [f'expected one Source line, "..\\*", found {len(lines)}: review this check']
    found = re.search(r'Excludes:\s*"([^"]*)"', lines[0], re.I)
    rules = [rule.strip() for rule in found[1].split(",") if rule.strip()] if found else []
    problems += [f"the installer would ship {path}" for path in BLOCKED if not excluded(path, rules)]
    problems += [f"the installer would leave out {path}" for path in SHIPPED if excluded(path, rules)]
    return problems


def check_dist(dist):
    if dist.is_symlink() or dist.is_junction():
        return [f"{dist.relative_to(ROOT)}: is a link"]
    problems = []
    for path in sorted(dist.rglob("*")):
        rel, name = path.relative_to(ROOT).as_posix(), path.name.lower()
        if path.is_symlink() or path.is_junction():
            problems.append(f"{rel}: is a link")
        elif any(part.lower() in BAD_DIRS for part in path.relative_to(dist).parts):
            problems.append(f"{rel}: private folder")
        elif any(fnmatchcase(name, pattern) for pattern in BAD_FILES):
            problems.append(f"{rel}: private file type")
        elif path.is_file():
            with path.open("rb") as file:
                data = file.read(4) if path.suffix.lower() in MEDIA else file.read()
            if data.startswith(b"PK\x03\x04"):
                problems.append(f"{rel}: a ZIP under another name")
            problems += [f"{rel}: {why}" for pattern, why in BAD_TEXT if pattern.search(data)]
    return problems


def main():
    problems = check_installer()
    print(f"Installer rules: {'FAILED' if problems else 'ok'} (the rules only, no installer was compiled)")
    dists = [ROOT / name for name in DISTS if (ROOT / name).is_dir()]
    if not dists:
        print("Site dist: not built, skipped")
    for dist in dists:
        found = check_dist(dist)
        print(f"{dist.relative_to(ROOT).as_posix()}: {'FAILED' if found else 'ok'}")
        problems += found
    for problem in problems:
        print("  -", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
