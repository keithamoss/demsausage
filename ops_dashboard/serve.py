#!/usr/bin/env python3
"""Serve the generated ops dashboard on a local port, safely.

A minimal HTTP server that serves ONLY dashboard.html (at / and
/dashboard.html) from the ops_dashboard folder. It deliberately refuses every
other path so the adjacent secrets/ folder and snapshots can never be exposed,
which is why plain `python -m http.server` must not be used here.

Usage (from the repository root):

    python ops_dashboard/serve.py            # http://localhost:8901/
    python ops_dashboard/serve.py 9000       # custom port

Forward the port from VS Code to open it on your machine. Re-running
generate_dashboard.py updates the file in place; just refresh the browser.
"""

import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parent / "dashboard.html"

DEFAULT_PORT = 8901


class DashboardOnlyHandler(BaseHTTPRequestHandler):
    """Request handler that serves dashboard.html and nothing else.

    Any path other than / or /dashboard.html gets a 404, so the server can
    never leak the adjacent secrets/ or snapshots/ folders.
    """

    def do_GET(self):
        """Serve the dashboard for the two allowed paths, 404 otherwise.

        Returns:
            None. The response is written to the client socket.
        """
        if self.path.split("?")[0] not in ("/", "/dashboard.html"):
            self.send_error(404, "Only the dashboard is served here")
            return
        if not DASHBOARD.exists():
            self.send_error(503, "dashboard.html not generated yet - run generate_dashboard.py")
            return

        body = DASHBOARD.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        """Silence per-request logging to keep the terminal clean.

        Parameters:
            format: printf-style format string supplied by the base class.
            *args: Values for the format string.

        Returns:
            None.
        """


def main():
    """Start the server on the requested (or default) port and block forever.

    Reads an optional port number from argv[1], binds to all interfaces so
    editor port-forwarding can reach it, and serves until interrupted. Uses a
    threading server so a browser holding one connection open (keep-alive,
    preconnect) can never block other requests or page refreshes.

    Returns:
        None.
    """
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    server = ThreadingHTTPServer(("0.0.0.0", port), DashboardOnlyHandler)
    print(f"Serving {DASHBOARD} on http://localhost:{port}/ (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
