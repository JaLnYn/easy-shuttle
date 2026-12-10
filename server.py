#!/usr/bin/env python3
"""Move files between your computer and this server. Standard library only."""
import json, mimetypes, os, re, shutil, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

HOME = Path(__file__).resolve().parent
# Uploads land in ./files. List more folders to share in dirs.json: {"videos": "~/path/to/videos"}
DIRS = {"files": HOME / "files"}
DIRS["files"].mkdir(exist_ok=True)
if (HOME / "dirs.json").is_file():
    for _k, _v in json.loads((HOME / "dirs.json").read_text()).items():
        DIRS.setdefault(_k, Path(_v).expanduser())
PORT = 8765
MAX = 2 * 1024**3
HOSTS = sys.argv[1:] or ["127.0.0.1"]
ALLOWED = {f"{h}:{PORT}" for h in HOSTS + ["localhost"]}

class H(BaseHTTPRequestHandler):
    def send(self, code, body=b"", ctype="application/json", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):  # blocks DNS rebinding
        if self.headers.get("Host") in ALLOWED:
            return True
        self.send(403)
        return False

    @staticmethod
    def resolve(key, rel):
        """Path for rel inside DIRS[key], or None if it is hidden or escapes the root."""
        if key not in DIRS:
            return None
        parts = [p for p in rel.split("/") if p]
        if any(p.startswith(".") for p in parts):
            return None
        base = DIRS[key].resolve()
        target = base.joinpath(*parts).resolve()
        return target if target == base or base in target.parents else None

    def find(self, path):
        parts = unquote(path).split("/", 3)
        if len(parts) == 4 and parts[1] == "f":
            f = self.resolve(parts[2], parts[3])
            if f and f.is_file():
                return parts[2], f
        return None, None

    @staticmethod
    def entries(key, folder):
        base = DIRS[key].resolve()
        out = []
        for f in (folder.iterdir() if folder.is_dir() else []):
            if f.name.startswith(".") or not (f.is_file() or f.is_dir()):
                continue
            rel = f.relative_to(base).as_posix()
            if not H.resolve(key, rel):
                continue  # symlink pointing outside the root
            s = f.stat()
            isdir = f.is_dir()
            out.append({"dir": key, "name": f.name, "sub": rel, "folder": isdir, "path": str(f),
                        "size": sum(1 for c in f.iterdir() if not c.name.startswith(".")) if isdir else s.st_size,
                        "time": s.st_mtime, "url": None if isdir else f"/f/{key}/{quote(rel)}"})
        return out

    def do_GET(self):
        if not self.trusted():
            return
        path = urlsplit(self.path).path
        if path == "/":
            return self.send(200, (HOME / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/list":
            q = parse_qs(urlsplit(self.path).query)
            key, sub = q.get("dir", [""])[0], q.get("sub", [""])[0]
            if key:
                folder = self.resolve(key, sub)
                if not folder or not folder.is_dir():
                    return self.send(404)
                out = self.entries(key, folder)
            else:
                out = [e for k, d in DIRS.items() for e in self.entries(k, d.resolve())]
            out.sort(key=lambda x: (not x["folder"], -x["time"]))
            return self.send(200, json.dumps(out).encode())
        _, f = self.find(path)
        if not f:
            return self.send(404)
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        inline = ctype.startswith(("image/", "video/", "audio/")) and "svg" not in ctype
        total = f.stat().st_size
        start, end, partial = 0, total - 1, False
        # Range requests let browsers seek in videos; Safari will not play video without them.
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and (m[1] or m[2]) and total:
            if m[1]:
                start, end = int(m[1]), min(int(m[2]) if m[2] else total - 1, total - 1)
            else:
                start = max(total - int(m[2]), 0)
            if start > end:
                return self.send(416, extra=[("Content-Range", f"bytes */{total}")])
            partial = True
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Disposition",
                         f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(f.name)}")
        self.end_headers()
        with f.open("rb") as src:
            src.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = src.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # browsers drop video connections mid-stream when seeking

    # The custom header forces a CORS preflight, so other websites cannot write here.
    def writable(self):
        if not self.trusted():
            return False
        if self.headers.get("X-Shuttle") != "1":
            self.send(403)
            return False
        return True

    def do_POST(self):
        if not self.writable():
            return
        size = int(self.headers.get("Content-Length", 0))
        if size > MAX:
            return self.send(413)
        raw = unquote(self.headers.get("X-Name", "file")).replace("\\", "/").split("/")[-1]
        name = re.sub(r"[^\w.\-]+", "-", raw).lstrip(".-")[-120:] or "file"
        folder = self.resolve("files", unquote(self.headers.get("X-Sub", "")))
        if not folder or not folder.is_dir():
            return self.send(404)
        f = folder / name
        if f.exists():
            f = f.with_name(f"{f.stem}-{time.time_ns() // 1000000}{f.suffix}")
        tmp = f.with_name(f".{f.name}.part")
        left = size
        with tmp.open("wb") as dst:
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                dst.write(chunk)
                left -= len(chunk)
        if left:
            tmp.unlink()
            return
        tmp.rename(f)
        self.send(200, json.dumps({"path": str(f)}).encode())

    def do_DELETE(self):
        if not self.writable():
            return
        key, f = self.find(urlsplit(self.path).path)
        if key != "files":
            return self.send(403)
        f.unlink()
        self.send(200)

servers = [ThreadingHTTPServer((h, PORT), H) for h in HOSTS]
for s in servers[1:]:
    threading.Thread(target=s.serve_forever, daemon=True).start()
servers[0].serve_forever()
