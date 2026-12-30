"""The screen and the door over HTTP, on this computer only.  python server.py [--port 8400] [--data data]"""
import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import agent
from canopy import Canopies, Refused, tell

HERE = Path(__file__).resolve().parent
KINDS = mimetypes.MimeTypes()  # the built-in list, not what this computer has registered
KINDS.add_type("font/woff2", ".woff2")


class Door(BaseHTTPRequestHandler):
    canopies = None
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        parts = [unquote(p) for p in url.path.split("/")[1:]]
        if not self.from_here():
            return
        if url.path == "/":
            self.send_screen("index.html")
        elif parts[0] == "screen":
            self.send_screen("/".join(parts[1:]))
        elif parts[0] == "files" and len(parts) > 2:
            self.answer(lambda: self.send_file(parts[1], "/".join(parts[2:])))
        elif not self.headers.get("X-Door"):
            self.send_json(404, {"refused": "There is nothing here."})
        elif url.path == "/canopies":
            self.answer(lambda: self.send_json(200, self.canopies.recent()))
        elif url.path == "/list":
            self.answer(lambda: self.send_json(200, self.canopies.list(query.get("for", ""), query.get("has", ""), int(query.get("most", 50)))))
        elif url.path == "/canopy":
            self.answer(lambda: self.send_canopy(query.get("name", ""), int(query.get("since", 0))))
        else:
            self.send_json(404, {"refused": "There is nothing here."})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self.from_here():
            return
        # a page from elsewhere can't send this header, so no website and no page made by an agent can use the door
        if not self.headers.get("X-Door"):
            return self.send_json(403, {"refused": "The door is only for the screen."})
        knock = {"/start": self.canopies.start, "/give": self.canopies.give, "/ask": self.canopies.ask, "/reply": self.canopies.reply}.get(self.path)
        if not knock:
            return self.send_json(404, {"refused": "There is nothing here."})
        self.answer(lambda: self.send_json(200, {"promise": knock(**json.loads(body))}))

    def from_here(self):
        ok = (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")
        if not ok:
            self.send_json(403, {"refused": "Only from this computer."})
        return ok

    def answer(self, do):
        try:
            do()
        except Refused as e:
            self.send_json(409, {"refused": str(e)})
        except (TypeError, ValueError) as e:
            self.send_json(400, {"refused": f"That could not be understood: {e}"})
        except ConnectionError:
            pass  # whoever knocked has left
        except Exception as e:
            self.send_json(500, {"refused": f"Something broke: {type(e).__name__}: {e}"})

    def send_canopy(self, name, since):
        rows = self.canopies.rows(name)
        if rows[-1][0] <= since:
            return self.send_json(200, None)
        canopy = self.canopies.look(name)
        for r in canopy["resources"].values():
            r["worked_out"]["file"] = bool(self.canopies.file(canopy, r["what_it_is"].split(": ")[0]))
        canopy["worked_out"]["folder"] = str(self.canopies.files_of(canopy))
        self.send_json(200, {"canopy": canopy, "last": rows[-1][0], "record": [
            {"id": i, "at": at, "by": by, "what": what, "promise": i if what == "asked" else d.get("promise"), "words": tell(what, d)}
            for i, at, by, what, d in rows if i > since]})

    def send_screen(self, file):
        path = (HERE / "screen" / file).resolve()
        if not path.is_relative_to(HERE / "screen") or not path.is_file():
            return self.send_json(404, {"refused": "There is no such file."})
        kind = KINDS.guess_type(path.name)[0] or "application/octet-stream"
        self.send(200, path.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))

    def send_file(self, name, file):
        path = self.canopies.file(self.canopies.look(name), file)
        if not path:
            return self.send_json(404, {"refused": "There is no such file."})
        kind = KINDS.guess_type(path.name)[0] or "text/plain"
        if kind.startswith("text/"):
            kind = ("text/plain" if kind not in ("text/html", "text/css", "text/javascript") else kind) + "; charset=utf-8"
        # sandbox: a page made by an agent runs as a stranger and can't touch the door
        self.send(200, path.read_bytes(), kind, {"Content-Security-Policy": "sandbox allow-scripts allow-popups allow-forms allow-modals"})

    def send_json(self, status, data):
        self.send(status, json.dumps(data).encode(), "application/json")

    def send(self, status, body, kind, headers=()):
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", **dict(headers)}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=8400)
    args.add_argument("--data", default=str(HERE / "data"))
    args = args.parse_args()
    agent.die_together()
    ThreadingHTTPServer.allow_reuse_address = False  # on Windows, reuse would let two servers share one port
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Door)
    Door.canopies = Canopies(args.data)
    Door.canopies.wake_after_a_stop()
    print(f"Open http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
