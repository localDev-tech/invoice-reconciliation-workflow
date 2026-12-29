"""Run the read-only HTTP reconciliation example on loopback."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from http_provider import HttpProvider
from workflow import connect, issue_invoice, reconcile


def main():
    class Provider(BaseHTTPRequestHandler):
        calls = 0

        def do_GET(self):
            type(self).calls += 1
            if self.path != "/invoices/inv-1/payment":
                self.send_error(404)
                return
            if type(self).calls == 1:
                self.send_error(503)
                return
            body = json.dumps({"event_id": "evt-1", "invoice_id": "inv-1",
                               "amount_minor": 12500, "currency": "USD",
                               "status": "succeeded"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    db = connect(":memory:")
    try:
        issue_invoice(db, "inv-1", 12500)
        provider = HttpProvider(f"http://127.0.0.1:{server.server_port}")
        print("First lookup:", reconcile(db, provider.lookup("inv-1")))
        print("Repeated lookup:", reconcile(db, provider.lookup("inv-1")))
        print("HTTP requests:", Provider.calls)
    finally:
        db.close()
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
