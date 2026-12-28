import sqlite3
import tempfile
import unittest
from pathlib import Path

from workflow import connect, issue_invoice, reconcile, fetch_with_retry, DemoProvider


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        issue_invoice(self.db, "inv-1", 12500)
        self.event = dict(event_id="evt-1", invoice_id="inv-1", amount_minor=12500,
                          currency="USD", status="succeeded")

    def tearDown(self):
        self.db.close()

    def state(self):
        return self.db.execute("SELECT state FROM invoices WHERE id='inv-1'").fetchone()[0]

    def test_success_and_duplicate(self):
        self.assertEqual(reconcile(self.db, self.event), "paid")
        self.assertEqual(reconcile(self.db, self.event), "duplicate:paid")
        self.assertEqual(self.state(), "paid")
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)

    def test_conflicting_event_id(self):
        reconcile(self.db, self.event)
        with self.assertRaises(ValueError):
            reconcile(self.db, dict(self.event, amount_minor=10))

    def test_mismatch_does_not_pay(self):
        self.assertEqual(reconcile(self.db, dict(self.event, amount_minor=12000)),
                         "review_amount_or_currency")
        self.assertEqual(self.state(), "issued")

    def test_failure_and_second_payment(self):
        self.assertEqual(reconcile(self.db, dict(self.event, status="failed")),
                         "review_provider_status")
        self.assertEqual(self.state(), "issued")
        self.assertEqual(reconcile(self.db, dict(self.event, event_id="evt-2")), "paid")
        self.assertEqual(reconcile(self.db, dict(self.event, event_id="evt-3")),
                         "review_additional_payment")

    def test_unknown_and_invalid(self):
        for event in (dict(self.event, invoice_id="missing"), dict(self.event, amount_minor=True)):
            with self.assertRaises(ValueError):
                reconcile(self.db, event)
        self.assertEqual(self.state(), "issued")

    def test_read_retry_and_limit(self):
        provider = DemoProvider()
        self.assertEqual(fetch_with_retry(provider, "inv-1")["status"], "succeeded")
        self.assertEqual(provider.calls, 3)
        with self.assertRaises(TimeoutError):
            fetch_with_retry(DemoProvider(), "inv-1", attempts=2)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            db = connect(path)
            issue_invoice(db, "inv-1", 12500)
            reconcile(db, self.event)
            db.close()
            db = connect(path)
            try:
                self.assertEqual(reconcile(db, self.event), "duplicate:paid")
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
