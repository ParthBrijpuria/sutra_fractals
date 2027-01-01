"""How an agent sees what it made: a file of its folder as it looks on a screen.  python look.py <folder>

Claude Code starts this beside the agent and speaks to it over MCP: one line of JSON for each message.
"""
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

SCREENS = {"computer": (1366, 768, 1, 2), "phone": (390, 844, 3, 1)}  # width and height; screens beside and below each other in one picture
PICTURES = 3  # at most, for one look
WAIT = 2500  # milliseconds that a page gets to draw itself
TOO_LONG = 40  # seconds for one picture
TOOL = {
    "name": "look",
    "description": "Shows you a page (HTML), an SVG or a picture from your folder as it looks on a screen, from top to bottom, one screen after the other. "
                   "It also tells you what went wrong in the page's scripts. Nothing from the web is loaded.",
    "inputSchema": {"type": "object", "required": ["file_path", "screen"], "properties": {
        "file_path": {"type": "string", "description": "path inside the folder"}, "screen": {"type": "string", "enum": list(SCREENS)}}},
}
# the page runs as a stranger, as on the program's own screen, so it says itself how tall it is and goes to its place
IN_PAGE = b"""<script>addEventListener("load", () => setTimeout(() => {
  parent.postMessage(document.documentElement.scrollHeight, "*"); scrollTo({top: +location.hash.slice(1), behavior: "instant"}) }, 300))</script>"""
FRAME = """<!doctype html><title>1</title><style>body{{margin:0;display:flex;flex-wrap:wrap;background:#888}}iframe{{border:0;background:#fff;width:{w}px;height:{h}px}}</style>
<script>onmessage = e => document.title = e.data</script>{frames}"""


def inside(folder, name):
    """The path of a file in the folder, or None. The name is judged as text first: Windows calls another computer as soon as it is asked about \\\\server\\share."""
    try:
        path = Path(os.path.abspath(folder / name))
        if path.is_relative_to(os.path.abspath(folder)):
            path = path.resolve()
            return path if path.is_relative_to(folder.resolve()) and path.is_file() else None
    except (OSError, ValueError):
        pass
    return None


def browser():
    places = [Path(os.environ[p]) / b for p in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData") if p in os.environ
              for b in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
    places.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    found = next((str(p) for p in places if p.exists()), None)
    if not found and sys.platform != "win32":  # Windows would look in the canopy's folder first, and run what an agent wrote there
        found = next(filter(None, map(shutil.which, ("google-chrome", "chromium", "microsoft-edge"))), None)
    if not found:
        raise RuntimeError("There is no Chrome or Edge on this computer, so nothing can be shown.")
    return found


def serve(folder):
    """The folder over HTTP. The browser gets it as its proxy too, so a page reaches nothing but this folder."""
    class Folder(BaseHTTPRequestHandler):
        def do_GET(self):
            at = urlsplit(self.path)
            if at.netloc not in ("", f"127.0.0.1:{self.server.server_port}"):
                return self.send_error(403)
            if at.path == "/" and at.query:
                return self.answer(unquote(at.query).encode(), "text/html")
            path = inside(folder, unquote(at.path).lstrip("/"))
            if not path:
                return self.send_error(404)
            kind, body = mimetypes.guess_type(path.name)[0] or "text/plain", path.read_bytes()
            self.answer(body + IN_PAGE if kind == "text/html" else body, kind, "sandbox allow-scripts allow-popups allow-forms")  # no modals: nobody is there to close an alert

        def answer(self, body, kind, policy=""):
            self.send_response(200)
            self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
            self.send_header("Content-Length", len(body))
            self.send_header("Content-Security-Policy", policy)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Folder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"127.0.0.1:{server.server_port}"


def look(folder, address, file, screen):
    """(pictures as PNG, how many screens the page is long, what its scripts complained about)"""
    path = inside(folder, file)
    if not path:
        raise ValueError(f"There is no file {file} in your folder.")
    w, h, beside, below = SCREENS[screen]
    page = f"http://{address}/{quote(path.relative_to(folder).as_posix())}"

    def show(first, count, size, *how):
        frames = "".join(f'<iframe src="{page}#{(first + i) * h}"></iframe>' for i in range(count))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own:
            how = [x.format(own=own) for x in how]
            done = subprocess.run([browser(), "--headless", f"--user-data-dir={own}/profile", "--no-first-run", "--hide-scrollbars", "--mute-audio",
                                   f"--proxy-server=http://{address}", "--proxy-bypass-list=<-loopback>", "--enable-logging=stderr",
                                   "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                                   # WebRTC goes past a proxy; browsers know this switch by one name or the other
                                   *(f"--{name}=disable_non_proxied_udp" for name in ("webrtc-ip-handling-policy", "force-webrtc-ip-handling-policy")),
                                   "--disable-features=IsolateSandboxedIframes",  # in a process of its own, a page would not get the time it is given
                                   f"--virtual-time-budget={WAIT}", f"--window-size={size[0]},{size[1]}", *how,
                                   f"http://{address}/?{quote(FRAME.format(w=w, h=h, frames=frames))}"],
                                  capture_output=True, timeout=TOO_LONG, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            picture = Path(own, "look.png")
            return done.stdout.decode(errors="replace"), done.stderr.decode(errors="replace"), picture.read_bytes() if picture.exists() else None

    dom, noise, _ = show(0, 1, (w, h), "--dump-dom")
    tall = re.search(r"<title>(\d+)</title>", dom)
    screens = max(1, -(-int(tall[1]) // h)) if tall else 1
    pictures, each = [], beside * below
    for first in range(0, min(screens, PICTURES * each), each):
        count = min(each, screens - first)
        picture = show(first, count, (w * min(count, beside), h * -(-count // beside)), "--screenshot={own}/look.png")[2]
        if not picture:
            raise RuntimeError("The browser gave no picture.")
        pictures.append(picture)
    wrong = list(dict.fromkeys(re.findall(r'CONSOLE[^\]]*\] "(Uncaught .*?)", source', noise)))
    return pictures, screens, wrong[:5]


def answer(folder, address, method, params):
    if method == "initialize":
        return {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "page", "version": "1"}}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method != "tools/call":
        return {}
    try:
        about = params["arguments"]
        pictures, screens, wrong = look(folder, address, about["file_path"], about["screen"])
    except subprocess.TimeoutExpired:
        return {"isError": True, "content": [{"type": "text", "text": f"The page was not finished after {TOO_LONG} seconds, so there is no picture. Perhaps a script in it never ends."}]}
    except (ValueError, KeyError, RuntimeError, OSError) as e:
        return {"isError": True, "content": [{"type": "text", "text": str(e)[:500]}]}
    w, h, beside, below = SCREENS[about["screen"]]
    words = f"On a {about['screen']} ({w} x {h}) it is {screens} screen{'s' * (screens > 1)} long."
    if screens > len(pictures) * beside * below:
        words += f" You see the first {len(pictures) * beside * below}."
    words += " Its scripts stopped with: " + "; ".join(wrong) if wrong else ""
    return {"content": [{"type": "text", "text": words},
                        *({"type": "image", "mimeType": "image/png", "data": base64.b64encode(p).decode()} for p in pictures)]}


if __name__ == "__main__":
    here = Path(sys.argv[1]).resolve()
    at = serve(here)
    for line in sys.stdin.buffer:
        asked = json.loads(line)
        if "id" in asked:  # the rest needs no answer
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": answer(here, at, asked["method"], asked.get("params") or {})}) + "\n")
            sys.stdout.flush()
