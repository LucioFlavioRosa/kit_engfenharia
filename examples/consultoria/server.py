"""Serviço sintético. A verificação exige comunicação entre o backend e o banco."""

import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with socket.create_connection(("db", 5432), 2):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
