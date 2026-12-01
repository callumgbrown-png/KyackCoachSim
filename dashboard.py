"""Serve the live stream page on this computer only: http://127.0.0.1:8765

  python dashboard.py [--port 8765]

Serves only: the page (dashboard.html), the promotion studio (league-promotion.html), runs/live/state.json, status.json and voice.json, and the
commentary clips runs/live/audio/<w|r>*.(wav|mp3), all written by live.py. plus scenery images and models under assets/.
Nothing else in the folder is reachable (match records hold the coaches' notebooks).
Point an OBS "Browser" source at the address, 1920 x 1080.
"""
import argparse
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
FILES = {"/": (HERE / "dashboard.html", "text/html; charset=utf-8"),
         "/league-promotion.html": (HERE / "league-promotion.html", "text/html; charset=utf-8"),
         "/state.json": (HERE / "runs" / "live" / "state.json", "application/json"),
         "/status.json": (HERE / "runs" / "live" / "status.json", "application/json"),
         "/voice.json": (HERE / "runs" / "live" / "voice.json", "application/json")}
# the stream page's scenery: only these kinds of file, only inside assets/
ASSET = re.compile(r"^/assets/((?:[A-Za-z0-9_-]+/){1,3}[A-Za-z0-9_-]+\.(jpg|png|gltf|bin))$")
# the extra race venues: only these named kinds of script, only inside river/
RIVER = re.compile(r"^/river/([a-z]+\.js)$")
ASSET_TYPES = {"jpg": "image/jpeg", "png": "image/png", "gltf": "model/gltf+json", "bin": "application/octet-stream"}
AUDIO = re.compile(r"^/audio/([wr][A-Za-z0-9_]{1,80}\.(wav|mp3))$")     # commentary clips written by live.py


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = self.path.split("?")[0]
        path, ctype = FILES.get(url, (None, None))
        clip = AUDIO.match(url)
        if clip:
            path = HERE / "runs" / "live" / "audio" / clip.group(1)
            ctype = "audio/mpeg" if clip.group(2) == "mp3" else "audio/wav"
        venue = RIVER.match(url)
        if venue:
            path, ctype = HERE / "river" / venue.group(1), "text/javascript; charset=utf-8"
        asset = ASSET.match(url)
        if asset:
            root = (HERE / "assets").resolve()
            wanted = (root / asset.group(1)).resolve()
            if root in wanted.parents:
                path, ctype = wanted, ASSET_TYPES[asset.group(2)]
        if path is None or not path.is_file():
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
