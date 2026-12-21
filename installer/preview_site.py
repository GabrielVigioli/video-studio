"""Prepare site/media/ with physical copies of the approved assets. With --serve, also preview the site on 127.0.0.1:8744.

    python installer/preview_site.py            # only the copies, then open site/index.html
    python installer/preview_site.py --serve    # copies plus the local server
"""
import argparse
import filecmp
import os
import re
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
MEDIA = SITE / "media"
HOST, PORT = "127.0.0.1", 8744

SAMPLES = "exports/validacao-03/elevenlabs"
FONTS = ("fonts.css", "InstrumentSans-latin.woff2", "InstrumentSans-latin-ext.woff2",
         "IBMPlexMono-400-latin.woff2", "IBMPlexMono-400-latin-ext.woff2")
COPIES = {  # name in site/media/ -> source in the project. Nothing else is copied.
    **{f"{i}.mp4": f"{SAMPLES}/demo_{i}/entrega/demo_{i}.mp4" for i in ("lowpoly", "comic", "orbit", "routes", "data")},
    "estilos.png": f"{SAMPLES}/estilos.png",
    "icon.png": "ui/icon.png",
    **{f"fonts/{name}": f"ui/fonts/{name}" for name in FONTS},
}

PUBLIC = {  # exact URL path -> file. Any other path is a 404.
    "/": SITE / "index.html",
    **{f"/{name}": SITE / name for name in ("index.html", "style.css", "site.js")},
    **{f"/media/{name}": MEDIA / name for name in COPIES},
}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".png": "image/png", ".woff2": "font/woff2", ".mp4": "video/mp4"}


def prepare():
    missing = [src for src in COPIES.values() if not (ROOT / src).is_file()]
    if missing:
        raise SystemExit("Arquivos que faltam no projeto:\n  " + "\n  ".join(missing))
    for folder in (SITE, MEDIA, MEDIA / "fonts"):
        folder.mkdir(exist_ok=True)
        if folder.is_symlink() or folder.is_junction():
            raise SystemExit(f"{folder} é um link. Apague o link e rode de novo.")
    for name, src in COPIES.items():
        source, target = ROOT / src, MEDIA / name
        if target.is_file() and not target.is_symlink() and filecmp.cmp(source, target, shallow=False):
            continue
        part = target.with_name(target.name + ".part")
        shutil.copyfile(source, part)
        os.replace(part, target)  # replaces an old link instead of writing through it
    print(f"{len(COPIES)} arquivos prontos em {MEDIA}")


def byte_range(header, size):
    """(status, first, last) for one Range header. A malformed or multiple range gets the whole file, as RFC 9110 allows."""
    whole = (200, 0, size - 1)
    match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", (header or "").strip())
    if not match or match.groups() == ("", ""):
        return whole
    first, last = match.groups()
    if not first:
        return (206, max(0, size - int(last)), size - 1) if int(last) and size else (416, 0, -1)
    if last and int(last) < int(first):
        return whole
    if int(first) >= size:
        return 416, 0, -1
    return 206, int(first), min(int(last or size), size - 1)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path = PUBLIC.get(self.path.split("?", 1)[0])
        if not path or not path.resolve().is_relative_to(SITE):
            return self.send_error(404)
        try:
            file = path.open("rb")
        except OSError:
            return self.send_error(404)
        with file:
            size = os.fstat(file.fileno()).st_size
            status, first, last = byte_range(self.headers.get("Range"), size)
            left = last - first + 1
            self.send_response(status)
            self.send_header("Content-Type", TYPES[path.suffix])
            self.send_header("Content-Length", str(left))
            self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            elif status == 416:
                self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command == "HEAD":
                return
            file.seek(first)
            try:
                while left > 0 and (chunk := file.read(min(left, 65536))):
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except ConnectionError:  # the browser drops the old request on every seek
                self.close_connection = True

    do_HEAD = do_GET


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows it would let two servers share the port


def main():
    parser = argparse.ArgumentParser(description="Prepara site/media/ e, com --serve, abre o site local.")
    parser.add_argument("--serve", action="store_true", help=f"serve o site em http://{HOST}:{PORT}/")
    args = parser.parse_args()
    prepare()
    if not args.serve:
        return
    with Server((HOST, PORT), Handler) as server:
        print(f"Site em http://{HOST}:{PORT}/  (Ctrl+C para parar)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
