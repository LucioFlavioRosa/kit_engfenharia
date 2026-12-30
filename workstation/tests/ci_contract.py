"""Reprodução sintética da proporção do relato. Não usa rotas de um cliente."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from kit_local import preparation, probes


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(422 if self.path == "/items" else 200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


def main():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        svc = {"web": {"state": "healthy", "ports": {"80": str(srv.server_port)}}}
        row = {"service": "web", "port": 80, "json": True}
        routes = [{**row, "path": "/demo/" + str(i)} for i in range(42)] + [
            {**row, "path": "/items"}
        ]

        def run():
            p = probes.validate({"endpoints": routes}, {})
            return preparation.summarize(
                {
                    "ok": True,
                    "required": ["test"],
                    "validations": {"test": {"ok": True}},
                },
                p,
                {},
                svc,
            )["readiness"]

        r = run()
        assert r["application_available"] and not r["verified"]
        assert sum(x["available"] for x in r["endpoints"]) == 42
        assert r["endpoints"][-1]["status"] == "unexpected_status"
        print("42/43, 422 inesperado bloqueou a prontidão")
        routes[-1]["required_query"] = ["page"]
        r = run()
        assert (
            not r["verified"] and r["endpoints"][-1]["status"] == "missing_parameters"
        )
        print("Parâmetro obrigatório ausente sinalizado")
        routes[-1]["query"] = {"page": 1}
        r = run()
        assert (
            r["verified"]
            and len(r["endpoints"]) == 43
            and all(x["available"] for x in r["endpoints"])
        )
        print("43/43 com parâmetros sintéticos")
    finally:
        srv.shutdown()
        srv.server_close()
        t.join()


if __name__ == "__main__":
    main()
