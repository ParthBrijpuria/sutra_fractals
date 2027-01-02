"""The screen and the door over HTTP, on this computer only.  python server.py [--port 8400] [--data data]"""
import argparse
import json
import mimetypes
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import agent
from canopy import SMALLEST, TRIES, Canopies, Refused, tell
from look import inside

HERE = Path(__file__).resolve().parent
KINDS = mimetypes.MimeTypes()  # the built-in list, not what this computer has registered
KINDS.add_type("font/woff2", ".woff2")
# kinds that their app only shows. Everything else goes to an editor: the app of .js or .py would run what an agent wrote
SHOWN = set(".html .htm .svg .png .jpg .jpeg .gif .webp .bmp .pdf .txt .csv .docx .xlsx .pptx .mp3 .wav .ogg .m4a .mp4 .webm .mov".split())
CONSTRAINTS = [["Promises at work at the same time", 1], ["Failures in a row, then it waits for you", TRIES], ["Least intelligence to start an agent, in US dollars", SMALLEST]]


def open_here(path):
    """Opens a file in an app of this computer, and says where. An agent made the file, so nothing may run it."""
    shown = path.suffix.lower() in SHOWN
    places = ("LOCALAPPDATA", "Programs/Microsoft VS Code/Code.exe"), ("PROGRAMFILES", "Microsoft VS Code/Code.exe")
    editor = next((p for p in (Path(os.environ[place], code) for place, code in places if place in os.environ) if p.exists()), None)
    if sys.platform != "win32" or not shown and (not editor or path.suffix.lower() == ".code-workspace"):  # a workspace can start programs
        return "browser"
    # with this variable, VS Code would run a .js file instead of showing it
    env = {k: v for k, v in os.environ.items() if k.upper() != "ELECTRON_RUN_AS_NODE"}
    how = {"env": env, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
           "creationflags": subprocess.CREATE_BREAKAWAY_FROM_JOB | subprocess.CREATE_NO_WINDOW}  # out of the job: it stays open when this program stops
    try:
        if shown:  # through a program of its own, because os.startfile can't leave the job
            subprocess.run([sys.executable, "-I", "-c", "import os, sys; os.startfile(sys.argv[1])", str(path)], check=True, timeout=20, **how)
        else:
            subprocess.Popen([str(editor), str(path)], **how)
    except (OSError, subprocess.SubprocessError):
        raise Refused(f"{path.name} could not be opened on this computer.") from None
    return "app" if shown else "editor"


def entry(canopy, i, at, by, what, d):
    """An entry of the record: in words, in its parts (`d`), and the run of an agent that it belongs to."""
    promise, run = i if what == "asked" else d.get("promise"), None
    if what in ("woke", "step", "reminded", "slept", "answered", "handed over"):
        way = canopy["promises"][promise]["worked_out"]["way"]
        run = next((w["id"] for w in reversed(way) if w["what"] == "woke" and w["id"] <= i), None)
        if what == "slept":  # the true cost, or what its steps add up to
            d = d | {k: w[k] for w in way if w["id"] == i for k in ("used", "estimate")}
    return {"id": i, "at": at, "by": by, "what": what, "promise": promise, "run": run, "words": tell(what, d), "d": d}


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
        elif url.path == "/list":
            self.answer(lambda: self.send_json(200, self.canopies.list(query.get("for", ""), query.get("has", ""), int(query.get("most", 50)))))
        elif url.path == "/canopy":
            self.answer(lambda: self.send_canopy(query.get("name", ""), int(query.get("since", 0)), max(1, int(query.get("most", 10)))))
        else:
            self.send_json(404, {"refused": "There is nothing here."})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self.from_here():
            return
        # a page from elsewhere can't send this header, so no website and no page made by an agent can use the door
        if not self.headers.get("X-Door"):
            return self.send_json(403, {"refused": "The door is only for the screen."})
        if self.path == "/open":
            return self.answer(lambda: self.send_json(200, {"opened": self.open(**json.loads(body))}))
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

    def send_canopy(self, name, since, most):
        """The canopy as it is, without what is long over: a canopy that lives long is as quick to open as a young one."""
        with self.canopies.lock:
            canopy, last = self.canopies.look(name), self.canopies.known[name][0]
            now = self.canopies.now.get(name, [])
            if last <= since:
                return self.send_json(200, {"last": last, "now": now})
            closed = [(i, p["worked_out"]["closed_as"] == "replaced by another promise") for i, p in canopy["promises"].items() if p["worked_out"]["standing"] == "closed"]
            over = [i for i, replaced in closed if not replaced][:-most] + [i for i, replaced in closed if replaced][:-most]
            made = [n for n, r in canopy["resources"].items() if r["worked_out"]["made_by"]][:-most]
            rows = self.canopies.rows(name, since, -1 if since else most * 10 + 1)
            more = {"promises": bool(over), "resources": bool(made), "record": not since and len(rows) > most * 10}
            left_out = {*over}, {*made}
            rows = rows[1 if more["record"] else 0:]
            if more["record"]:  # no run of an agent is cut, and the present work is always there in full
                rows = self.canopies.rows(name, min(entry(canopy, *r)["run"] or r[0] for r in rows) - 1)
                present = {i for i, p in canopy["promises"].items() if p["worked_out"]["standing"] != "closed"} or {*[*canopy["promises"]][-1:]}
                rows = [r for r in self.canopies.rows(name, min(present, default=last) - 1) if r[0] < rows[0][0] and (r[0] in present or r[4].get("promise") in present)] + rows
            data = json.dumps({
                "canopy": {**canopy, "promises": {i: p for i, p in canopy["promises"].items() if i not in left_out[0]},
                           "resources": {n: {**r, "worked_out": {**r["worked_out"], "file": bool(self.canopies.file(canopy, n)), "changed": self.canopies.changed_since(canopy, n)}}
                                         for n, r in canopy["resources"].items() if n not in left_out[1]},
                           "worked_out": {**canopy["worked_out"], "folder": str(self.canopies.files_of(canopy)), "constraints": CONSTRAINTS}},
                "last": last, "now": now, "more": more, "record": [entry(canopy, *row) for row in rows]})
        self.send(200, data.encode(), "application/json")

    def send_screen(self, file):
        path = inside(HERE / "screen", file)
        if not path:
            return self.send_json(404, {"refused": "There is no such file."})
        kind = KINDS.guess_type(path.name)[0] or "application/octet-stream"
        self.send(200, path.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))

    def open(self, name, file):
        canopy = self.canopies.look(name)
        path = self.canopies.file(canopy, file)
        if not path:
            raise Refused(f"There is no file {file} any more.")
        if path.relative_to(self.canopies.files_of(canopy).resolve()).parts[0].lower() == agent.KEPT:
            return "browser"  # an app could change what was accepted
        return open_here(path)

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
    ThreadingHTTPServer.request_queue_size = 128  # with the usual 5, Windows turns knocks away when many come at once
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Door)
    Door.canopies = Canopies(args.data)
    Door.canopies.wake_after_a_stop()
    print(f"Open http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
