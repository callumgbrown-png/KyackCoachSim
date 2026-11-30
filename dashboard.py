"""Serve the live stream page on this computer only: http://127.0.0.1:8765

  python dashboard.py [--port 8765]

Serves exactly three things: the page (dashboard.html), runs/live/state.json and runs/live/status.json,
written by live.py. Nothing else in the folder is reachable (match records hold the coaches' notebooks).
Point an OBS "Browser" source at the address, 1920 x 1080.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
FILES = {"/": (HERE / "dashboard.html", "text/html; charset=utf-8"),
         "/state.json": (HERE / "runs" / "live" / "state.json", "application/json"),
         "/status.json": (HERE / "runs" / "live" / "status.json", "application/json")}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path, ctype = FILES.get(self.path.split("?")[0], (None, None))
        if path is None or not path.exists():
            self.send_error(404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Stream page: http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
