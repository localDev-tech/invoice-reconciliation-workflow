import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError

from http_provider import HttpProvider
from workflow import connect, issue_invoice, reconcile


class HttpProviderTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.calls.append(self.path)
                status, data = owner.responses.pop(0)
                body = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.delays = []
        self.provider = HttpProvider(f"http://127.0.0.1:{self.server.server_port}", sleep=self.delays.append)
        self.payment = dict(event_id="evt-1", invoice_id="inv-1", amount_minor=12500,
                            currency="USD", status="succeeded")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_transient_errors_retry_read(self):
        self.responses.extend([(503, {}), (429, {}), (200, self.payment)])
        self.assertEqual(self.provider.lookup("inv-1"), self.payment)
        self.assertEqual(self.calls, ["/invoices/inv-1/payment"] * 3)
        self.assertEqual(self.delays, [0.25, 0.5])

    def test_permanent_error_stops(self):
        self.responses.append((404, {}))
        with self.assertRaises(HTTPError):
            self.provider.lookup("inv-1")
        self.assertEqual(len(self.calls), 1)

    def test_retry_limit(self):
        self.responses.extend([(503, {})] * 3)
        with self.assertRaises(HTTPError):
            self.provider.lookup("inv-1")
        self.assertEqual(len(self.calls), 3)

    def test_mismatched_reference_and_amount_type_rejected(self):
        for data in (dict(self.payment, invoice_id="other"), dict(self.payment, amount_minor=True)):
            self.responses.append((200, data))
            with self.assertRaises(ValueError):
                self.provider.lookup("inv-1")

    def test_http_result_reconciles_once(self):
        self.responses.extend([(200, self.payment), (200, self.payment)])
        db = connect(":memory:")
        try:
            issue_invoice(db, "inv-1", 12500)
            self.assertEqual(reconcile(db, self.provider.lookup("inv-1")), "paid")
            self.assertEqual(reconcile(db, self.provider.lookup("inv-1")), "duplicate:paid")
        finally:
            db.close()
