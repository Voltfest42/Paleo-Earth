"""Serve the Paleo Earth frontend on IPv4 loopback for local review."""

import argparse
import errno
from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
from threading import Thread
import webbrowser


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


class Frontend(SimpleHTTPRequestHandler):
    # Windows registry associations can give JS modules a non-script MIME type.
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        # Revalidate frontend code on reload, while keeping large textures cached.
        if self.path.split("?", 1)[0].endswith(("/", ".html", ".js", ".css", ".json")):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        path = Path(self.translate_path(self.path)).resolve()
        if path == ROOT:
            path = ROOT / "index.html"
        if ROOT in path.parents and path.is_file():
            top = path.relative_to(ROOT).parts[0]
            if top in {"js", "audio", "data", "textures", "images", "index.html",
                       "style.css", "og-preview.jpg"} or top.startswith("favicon"):
                return super().send_head()
        self.send_error(404)
        return None


class LocalServer(ThreadingHTTPServer):
    # A second Python listener must never share an existing port on Windows.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def bind_server():
    for port in (8000, 8001, 0):  # Let the OS choose if both ports are busy.
        try:
            return LocalServer((HOST, port), Frontend)
        except OSError as exc:
            if not port or exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            print(f"Port {port} is unavailable. Trying another port.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Open the default browser")
    args = parser.parse_args()
    with bind_server() as server:
        port = server.server_port
        url = f"http://{HOST}:{port}/index.html"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection(HOST, port, timeout=5)
            try:
                connection.request("HEAD", "/index.html")
                if connection.getresponse().status != 200:
                    raise SystemExit("Local check failed. Could not serve index.html.")
            finally:
                connection.close()
            print(f"\nPaleo Earth is ready at {url}")
            print("Keep this window open. Press Ctrl+C to stop the server.\n")
            if args.open:
                webbrowser.open(url)
            # Timed waits keep Ctrl+C responsive on Windows with older Python.
            while thread.is_alive():
                thread.join(timeout=0.5)
        except KeyboardInterrupt:
            print("\nStopping Paleo Earth.")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
